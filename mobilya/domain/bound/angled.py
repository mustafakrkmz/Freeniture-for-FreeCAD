"""Bound parts between faces at an angle (stage BP4). Pure Python: no FreeCAD, no Qt.

The board stays a flat panel: its thickness runs square to its placing face exactly as in stage BP1 (every placing
mode, the copies, the alignment). Across the board, a face that ends it in direction a or b may stand at an angle (a
``Slant``): a sloped attic ceiling, a wall at an angle, the face of a board standing at an angle. Each face becomes a
half-space (``outline.Half``) on the side it looks to, moved by its gap along its normal (a uniform gap along a
slope); a square face of a direction whose other face is at an angle keeps BP1's meaning (the board runs from it
towards the other face). The board of each copy is the solid those half-spaces and its two thickness planes leave
(``outline.build``): a trapezoid, a triangle or another convex outline, with a bevelled edge where a face tilts
across the thickness (a shelf against a slope). Its box (the rectangle it is cut from) gives the copy's ``low`` and
``high`` — still ``Lin``s with the native terms of the faces, the angles as constant coefficients.

Order of choosing, in the workshop's words: the faces at an angle first, the others after them — a direction may have
two faces that are not parallel (a wedge between two walls), and the other direction then closes it (with two faces, a
fixed size, or **up to the point** where the wedge's faces meet: a triangle). The direction a face at an angle ends is
the in-plane axis it looks along most; a direction with a square face takes that face's axis. A fixed size measured
from a face at an angle is the size of the rectangle the board is cut from in that direction: the far end is square,
that far from the nearest point of the face (a 400 mm shelf under a slope is 400 mm on the cut list).

**Corners** (``BoundPart.corners``, per face a1 a2 b1 b2):

- ``cut`` (default): the end is cut along the face — true contact;
- ``square``: the end is square to the board at the nearest point of the face (the board stays clear of it; simpler for
  the saw);
- ``bisector``: two boards meeting at an angle (also at 90°) are both cut to the plane through the line where their
  inner faces meet and the line where their outer faces meet — a mitre. The other board must be a bound part; it gets
  the same cut (``Solution.cuts``, applied by ``solve_all``), so both are made in the same step.
"""
from dataclasses import replace
import math
from typing import Any, Iterable

from mobilya.i18n import tr
from .geometry import SIDES, Lin, Plane, Slant, dot, side_axis, side_of
from .outline import EmptyBoard, Half, OpenBoard, build as build_solid, square
from .spec import MAX_SIZE, BoundPart, copy_role

MIN_ANGLE = 5.0          # degrees: a face meeting the board flatter than this cannot end it
FAR_AWAY = 1.0e6         # mm: where a fixed size from a face at an angle is first closed
TOUCH = 1e-6


def _sign(value: float) -> int:
    return 1 if value > 0 else -1


def _param(params: str, prop: str, value: float) -> Lin:
    return Lin.native(f"{params}.{prop}", value) if params else Lin.constant(value)


def _component(plane: Plane | Slant, axis: int) -> float:
    if isinstance(plane, Plane):
        return float(plane.sign) if plane.axis == axis else 0.0
    return plane.normal[axis]


def _face_half(plane: Plane | Slant, gap: Lin, tag: str) -> Half:
    """The side a face looks to, moved by the gap along its normal."""
    if isinstance(plane, Plane):
        return square(plane.axis, plane.sign, plane.coordinate + gap.scale(plane.sign), tag)
    return Half(plane.normal, plane.offset + gap, tag)


def _along(plane: Plane | Slant, axis: int) -> float:
    """Where a face crosses the host's ``axis`` through the host's origin (a face square to the axis: its coordinate)."""
    if isinstance(plane, Plane):
        return plane.coordinate.value
    return plane.offset.value / plane.normal[axis]


def _toward(plane: Plane | Slant, axis: int, d: int, gap: Lin, tag: str) -> Half:
    """The side of a face the board lies on when it runs ``d`` along ``axis`` from it, moved by the gap into the
    board."""
    if isinstance(plane, Plane):
        return square(axis, d, plane.coordinate + gap.scale(d), tag)
    s = 1.0 if plane.normal[axis] * d > 0 else -1.0
    return Half(tuple(s * v for v in plane.normal), plane.offset.scale(s) + gap, tag)


def _label(result: Any, slot: str) -> str:
    return result.labels.get(slot, slot)


def build(result: Any, spec: BoundPart, planes: dict, params: str, found: dict, scene: Any) -> None:
    """Fill ``result`` (a ``solver.Solution``) with the copies of a board between faces at an angle, or its
    problems."""
    from .solver import Copy, _bases
    problems = result.problems
    start = planes["start"]
    if isinstance(start, Slant):
        problems.append(tr("A board does not lie on a sloped face: choose a level or upright placing face; a slope can "
                           "end the board in direction a or b."))
        return
    end = planes.get("end")
    if end is not None and (isinstance(end, Slant) or end.axis != start.axis):
        problems.append(tr("The start and the end face must be parallel: the copies are spread between them."))
        return
    t = start.axis
    across = [i for i in range(3) if i != t]
    for slot, kind in spec.corners:
        if slot not in planes:
            problems.append(tr("There is no face at {slot} to cut: that end of the board has a fixed size.", slot=slot))
    if problems:
        return
    axes = _axes(result, spec, planes, t, across)
    if axes is None:
        return
    ax_a, ax_b = axes
    halves: list[Half] = []
    senses: dict[str, int] = {}
    pending: list[tuple] = []           # fixed sizes from a face at an angle: their far end comes from the solid
    for name, span, axis in (("a", spec.a, ax_a), ("b", spec.b, ax_b)):
        made = _direction(result, name, span, axis, planes, params)
        if made is None:
            continue
        direction_halves, d, later = made
        halves.extend(direction_halves)
        senses[name] = d
        if later is not None:
            pending.append(later)
    if problems:
        return
    result.axes = {"t": t, "a": ax_a, "b": ax_b}
    thick = _param(params, "Thickness", spec.thickness)
    bases, e = _bases(result, spec, planes, params, thick)
    if problems:
        return
    bisector = [slot for slot, kind in spec.corners if kind == "bisector"]
    if bisector and len(bases) > 1:
        problems.append(tr("A bisector corner joins one board to one board: it needs a single copy."))
        return
    da, db = senses["a"], senses["b"]
    sense_of = {"a1": (ax_a, da), "a2": (ax_a, -da), "b1": (ax_b, db), "b2": (ax_b, -db)}
    for index, base in enumerate(bases, 1):
        far = base + thick.scale(e)
        low_t, high_t = (base, far) if e > 0 else (far, base)
        slab = [square(t, e, base, "t1"), square(t, -e, far, "t2")]
        def squared(solid):
            for slot, kind in spec.corners:
                if solid is not None and kind == "square" and isinstance(planes[slot], Slant):
                    solid = _squared(result, solid, slot, *sense_of[slot])
            return solid
        solid = squared(_sized(result, slab + halves, pending, squared))
        if solid is None:
            return
        for slot in bisector:
            solid = _bisector(result, spec, solid, slot, planes, found, scene, t, (low_t, high_t))
            if solid is None:
                return
        low, high = solid.bounds()
        for name, axis in (("a", ax_a), ("b", ax_b)):
            length = high[axis] - low[axis]
            if length > MAX_SIZE + 1e-6:
                problems.append(tr("Direction {name} would be {size} mm long; a board is at most {maximum} mm.",
                                   name=name, size=f"{round(length, 1):g}", maximum=f"{MAX_SIZE:g}"))
                return
        lows = [solid.low(i) for i in range(3)]
        highs = [solid.high(i) for i in range(3)]
        lows[t], highs[t] = low_t, high_t
        box = math.prod(high[i] - low[i] for i in range(3))
        filled = abs(solid.volume - box) <= 1e-6 * max(1.0, box)     # square ends everywhere: a plain box
        result.copies.append(Copy(copy_role(spec.role, index), index, tuple(lows), tuple(highs),
                                  None if filled else solid))
    result.faces = {"a1": (ax_a, -da), "a2": (ax_a, da), "b1": (ax_b, -db), "b2": (ax_b, db), "t1": (t, -e),
                    "t2": (t, e)}


def _axes(result: Any, spec: BoundPart, planes: dict, t: int, across: list[int]) -> tuple[int, int] | None:
    """The host axes of directions a and b: a square face fixes its direction's axis; a direction with faces at an
    angle only takes the in-plane axis its first face looks along most (or the axis the other direction leaves)."""
    problems = result.problems
    fixed: dict[str, int | None] = {}
    for name in ("a", "b"):
        square_faces = [planes[slot] for slot in (f"{name}1", f"{name}2")
                        if slot in planes and isinstance(planes[slot], Plane)]
        axes = {plane.axis for plane in square_faces}
        if len(axes) > 1:
            problems.append(tr("The two faces of direction {name} must be parallel.", name=name))
            return None
        fixed[name] = axes.pop() if axes else None
    if t in fixed.values():
        problems.append(tr("The three directions of a bound part must be across each other: the placing face, "
                           "direction a and direction b need faces looking along three different axes."))
        return None
    a, b = fixed["a"], fixed["b"]
    if a is None and b is None:
        normal = planes["a1"].normal
        a = max(across, key=lambda i: abs(normal[i]))
        b = next(i for i in across if i != a)
    elif a is None:
        a = next(i for i in across if i != b)
    elif b is None:
        b = next(i for i in across if i != a)
    if a == b:
        problems.append(tr("The three directions of a bound part must be across each other: the placing face, "
                           "direction a and direction b need faces looking along three different axes."))
        return None
    limit = math.sin(math.radians(MIN_ANGLE))
    for name, axis in (("a", a), ("b", b)):
        for slot in (f"{name}1", f"{name}2"):
            plane = planes.get(slot)
            if isinstance(plane, Slant) and abs(plane.normal[axis]) < limit:
                problems.append(tr("{face} runs along direction {name} (it meets the board at less than {angle}°): "
                                   "it cannot end the board in that direction.", face=_label(result, slot), name=name,
                                   angle=f"{MIN_ANGLE:g}"))
    return None if problems else (a, b)


def _direction(result: Any, name: str, span: Any, axis: int, planes: dict, params: str
               ) -> tuple[list[Half], int] | None:
    """The half-spaces of one direction and its sense ``d`` along its axis (from the first face towards the
    second)."""
    problems = result.problems
    upper = name.upper()
    first = planes[f"{name}1"]
    second = planes.get(f"{name}2")
    gap1 = _param(params, f"Gap{upper}1", span.first.gap)
    tag1, tag2 = f"{name}1", f"{name}2"
    if second is not None:
        gap2 = _param(params, f"Gap{upper}2", span.second.gap)
        if isinstance(first, Plane) and isinstance(second, Plane):
            diff = second.coordinate.value - first.coordinate.value
            if abs(diff) < 1e-6:
                problems.append(tr("The two faces of direction {name} lie in one plane.", name=name))
                return None
            d = _sign(diff)
            return [square(axis, d, first.coordinate + gap1.scale(d), tag1),
                    square(axis, -d, second.coordinate - gap2.scale(d), tag2)], d, None
        # November 2026: the board runs from the first face towards the second whichever way the faces look (a face
        # flush with the board's end, as the front edges of the sides seen from a turned shelf, looks away from it).
        diff = _along(second, axis) - _along(first, axis)
        if abs(diff) < 1e-6:
            d = -_sign(_component(second, axis)) if isinstance(first, Plane) else _sign(_component(first, axis))
        else:
            d = _sign(diff)
        return [_toward(first, axis, d, gap1, tag1), _toward(second, axis, -d, gap2, tag2)], d, None
    if span.sense == "point":
        return [_face_half(first, gap1, tag1)], _sign(_component(first, axis)), None
    size = _param(params, f"Size{upper}", span.size)
    if isinstance(first, Plane):
        d = first.sign if span.sense == "out" else -first.sign
        low = first.coordinate + gap1.scale(d)
        return [square(axis, d, low, tag1), square(axis, -d, low + size.scale(d), tag2)], d, None
    n = first.normal
    if span.sense == "out":
        d = _sign(n[axis])
        return [Half(n, first.offset + gap1, tag1)], d, (axis, d, size, tag2)
    d = -_sign(n[axis])
    return [Half(tuple(-v for v in n), (first.offset - gap1).scale(-1.0), tag1)], d, (axis, d, size, tag2)


def _sized(result: Any, halves: list[Half], pending: list[tuple], squared: Any):
    """The solid, with the square far end of every fixed size measured from a face at an angle: first the solid up to
    a far-away plane (its square corners made), then the end ``size`` beyond its nearest point along the direction."""
    if not pending:
        return _solid(result, halves)
    reach = [square(axis, -d, Lin.constant(d * FAR_AWAY), f"{tag}~") for axis, d, _, tag in pending]
    rough = squared(_solid(result, halves + reach))
    if rough is None:
        return None
    ends = []
    for axis, d, size, tag in pending:
        index = min(range(len(rough.points)), key=lambda k: d * rough.points[k][axis])
        ends.append(square(axis, -d, rough.lins[index][axis] + size.scale(d), tag))
    return _solid(result, halves + ends)


def _solid(result: Any, halves: list[Half]):
    try:
        return build_solid(halves)
    except OpenBoard:
        result.problems.append(tr("The faces do not close the board on every side: give the open direction a second "
                                  "face or a fixed size."))
    except EmptyBoard:
        result.problems.append(tr("The faces leave no room for the board: with the gaps they cross before it "
                                  "begins."))
    return None


def _squared(result: Any, solid: Any, slot: str, axis: int, d: int):
    """The end at ``slot`` square to the board, at the nearest point of the face (the board stays clear of it).
    ``d``: the side of the end the board lies on, along ``axis``."""
    touching = solid.on(slot)
    if not touching:
        return solid
    index = max(range(len(solid.points)), key=lambda k: (d * solid.points[k][axis]
                                                          if solid.points[k] in touching else -math.inf))
    coordinate = solid.lins[index][axis]
    original = next(h for h in solid.halves if h.tag == slot)
    halves = [h for h in solid.halves if h.tag != slot] + [square(axis, d, coordinate, slot)]
    squared = _solid(result, halves)
    if squared is None:
        return None
    if any(original.distance(p) < -1e-6 for p in squared.points):      # keep clear of the face everywhere
        squared = _solid(result, halves + [replace(original, tag=f"{slot}~")])
    return squared


def _bisector(result: Any, spec: BoundPart, solid: Any, slot: str, planes: dict, found: dict, scene: Any, t: int,
              slab: tuple[Lin, Lin]):
    """Both boards cut to the plane through the line where their inner faces meet and the line where their outer
    faces meet (a mitre)."""
    from .scene import Resolved
    from .solver import plane_in
    problems = result.problems
    item = found.get(slot)
    if not isinstance(item, Resolved):
        return solid                    # an orphan: the end stays cut along the face's last place
    owner = scene.owners.get(item.box.owner) if scene is not None else None
    if owner is None or owner.kind != "bound":
        problems.append(tr("A bisector corner cuts both boards: {face} must be a face of another bound part (cut along "
                           "it or square instead).", face=_label(result, slot)))
        return None
    box, side = item.box, item.side
    if box.thickness_axis != side_axis(side):
        problems.append(tr("A bisector corner meets the other board's large face, not its edge: {face}.",
                           face=_label(result, slot)))
        return None
    near = planes[slot]
    gap = Lin.constant(0.0)
    if isinstance(near, Plane):
        normal = tuple(float(near.sign) if i == near.axis else 0.0 for i in range(3))
        offset_near = near.coordinate.scale(float(near.sign))
    else:
        normal, offset_near = near.normal, near.offset
    far = plane_in(result.host, box, side_of(side_axis(side), -1 if side[0] == "+" else 1))
    offset_far = (far.coordinate.scale(float(far.sign)) if isinstance(far, Plane) else far.offset).scale(-1.0)
    n_t = normal[t]
    perpendicular = [0.0 if i == t else normal[i] for i in range(3)]
    length = math.sqrt(dot(perpendicular, perpendicular))
    if length < 1e-6:
        problems.append(tr("A bisector corner needs the boards at an angle: {face} is parallel to this board.",
                           face=_label(result, slot)))
        return None
    v = tuple(c / length for c in perpendicular)
    centre = result.host.frame.local(box.frame.world(box.centre()))
    low_t, high_t = slab
    middle = (low_t.value + high_t.value) / 2
    inner_t, outer_t = (high_t, low_t) if centre[t] > middle else (low_t, high_t)

    def point(level: Lin, offset: Lin) -> tuple[Lin, Lin, Lin]:
        sigma = (offset - level.scale(n_t) + gap).scale(1.0 / length)
        return tuple((level if i == t else Lin.constant(0.0)) + sigma.scale(v[i]) for i in range(3))
    p_in = point(inner_t, offset_near)
    p_out = point(outer_t, offset_far)
    unit_t = tuple(1.0 if i == t else 0.0 for i in range(3))
    along = (unit_t[1] * normal[2] - unit_t[2] * normal[1], unit_t[2] * normal[0] - unit_t[0] * normal[2],
             unit_t[0] * normal[1] - unit_t[1] * normal[0])
    diff = tuple(p_out[i].value - p_in[i].value for i in range(3))
    m = (along[1] * diff[2] - along[2] * diff[1], along[2] * diff[0] - along[0] * diff[2],
         along[0] * diff[1] - along[1] * diff[0])
    size = math.sqrt(dot(m, m))
    if size < 1e-9:
        problems.append(tr("A bisector corner needs the boards at an angle: {face} is parallel to this board.",
                           face=_label(result, slot)))
        return None
    m = tuple(c / size for c in m)
    inside = solid.centre()
    base = tuple(p.value for p in p_in)
    if dot(m, inside) < dot(m, base):
        m = tuple(-c for c in m)
    offset = Lin.constant(0.0)
    for i in range(3):
        if abs(m[i]) > 1e-15:
            offset = offset + p_in[i].scale(m[i])
    halves = [h for h in solid.halves if h.tag != slot] + [Half(m, offset, slot)]
    mitred = _solid(result, halves)
    if mitred is None:
        return None
    host = result.host
    tag = f"cut:{result.name or spec.role}"
    result.cuts.append((box.owner, box.role, host.frame.direction(tuple(-c for c in m)), host.frame.world(base), tag))
    return mitred


# ---------------------------------------------------------------------------------------------- other boards
def box_halves(solution: Any, copy: Any) -> list[Half]:
    """A copy's box as half-spaces named by the board's faces."""
    halves = []
    for face, (axis, sign) in solution.faces.items():
        coordinate = copy.high[axis] if sign > 0 else copy.low[axis]
        halves.append(square(axis, -sign, coordinate, face))
    return halves


def apply_cuts(solution: Any, results: dict) -> None:
    """The cuts a bisector corner asks of the other boards (solved before it: it depends on them)."""
    for owner, role, normal, point, tag in solution.cuts:
        target = results.get(owner)
        if target is None or not target.ok or target.host is None:
            continue
        for index, copy in enumerate(target.copies):
            if copy.role != role:
                continue
            frame = target.host.frame
            n = frame.local_direction(normal)
            p = frame.local(point)
            half = Half(n, Lin.constant(dot(n, p)), tag)
            halves = [h for h in (copy.outline.halves if copy.shaped else box_halves(target, copy)) if h.tag != tag]
            try:
                solid = build_solid(halves + [half])
            except (OpenBoard, EmptyBoard):
                target.warnings.append(tr("The bisector corner of {part} could not cut {other}.",
                                          part=solution.spec.label or solution.name, other=role))
                continue
            target.copies[index] = replace(copy, outline=solid)


def reaches(copy: Any, low: Iterable[float], high: Iterable[float], margin: float) -> bool:
    """Whether a shaped copy reaches more than ``margin`` into a box (host frame extents) in every direction."""
    low, high = tuple(low), tuple(high)
    halves = list(copy.outline.halves)
    for axis in range(3):
        halves.append(square(axis, 1, Lin.constant(low[axis]), "box"))
        halves.append(square(axis, -1, Lin.constant(high[axis]), "box"))
    try:
        common = build_solid(halves)
    except (OpenBoard, EmptyBoard):
        return False
    lo, hi = common.bounds()
    return all(hi[i] - lo[i] > margin for i in range(3))


def true_sides(copy: Any) -> tuple[str, ...]:
    """The sides of a shaped copy's box that are faces of the board (another part may be bound to them)."""
    found = []
    for side in SIDES:
        axis, sign = side_axis(side), (1 if side[0] == "+" else -1)
        if any(abs(face.normal[axis] - sign) < TOUCH for face in copy.outline.faces):
            found.append(side)
    return tuple(found)


__all__ = ["apply_cuts", "box_halves", "build", "reaches", "true_sides"]
