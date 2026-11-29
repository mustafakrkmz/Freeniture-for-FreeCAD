"""Where a clicked space is, in the words of the workshop (November 2026, the bound part revision, stage 4). Pure Python.

A click outside a cabinet (a niche between walls, the space between two cabinets, under a sloped ceiling) opens the
same card as a click into a cabinet: "What goes into this space?", the kind, how many and one button. The card's line
under its title says where the space is, from the faces that close it on the left and on the right of the clicked
object's frame, and how large it is: "Niche between Wall 1 and Wall 3 · 1000 × 2600 mm · under the sloped ceiling".
"""
from dataclasses import replace
from typing import Any

from mobilya.domain.bound.spec import BoundPart, FaceRef
from mobilya.i18n import tr

KINDS = ("niche", "cabinets", "between", "front")


def _owner(scene: Any, bound: Any) -> Any:
    return scene.owners.get(bound.ref.object) if bound is not None and bound.found else None


def name_of(scene: Any, bound: Any) -> str:
    """A wall, the floor or a slope by its own name ("Wall 1"); a cabinet or a bound part by the object's name."""
    ref = bound.ref
    owner = scene.owners.get(ref.object)
    box = scene.boxes.get((ref.object, ref.role))
    if owner is not None and owner.kind != "room":
        return owner.label
    return box.label if box is not None else ref.role


def kind_of(scene: Any, space: Any) -> str:
    """"niche" (walls on both sides), "cabinets" (two cabinets), "between" (two other faces), "front" (open)."""
    left, right = space.bound(0, -1), space.bound(0, 1)
    if not (left.found and right.found):
        return "front"
    first, second = _owner(scene, left), _owner(scene, right)
    kinds = {getattr(first, "kind", ""), getattr(second, "kind", "")}
    if kinds == {"room"}:
        return "niche"
    if kinds == {"cabinet"} and left.ref.object != right.ref.object:
        return "cabinets"
    return "between"


GRID = (0.0, 0.5, 1.0)              # the space's footprint is looked at in 3 × 3 points
SLACK = 1.0                         # mm: a slope this close to the flat ceiling counts as the ceiling


def _footprint(space: Any) -> list[tuple[float, float, float]]:
    """World points over the space's floor plan (its frame's x and y, at the clicked point's height). The bounds'
    distances are measured from the clicked point (``pick.space_at``; inside the space behind a door or a front)."""
    hit = space.hit
    origin = hit.point if hit is not None and not hit.see_through else space.point
    centre = space.frame.local(origin)
    spans = []
    for axis in (0, 1):
        low, high = space.bound(axis, -1), space.bound(axis, 1)
        spans.append((centre[axis] - (low.distance if low.found else 0.0),
                      centre[axis] + (high.distance if high.found else 0.0)))
    points = []
    for u in GRID:
        for v in GRID:
            local = list(centre)
            local[0] = spans[0][0] + u * (spans[0][1] - spans[0][0])
            local[1] = spans[1][0] + v * (spans[1][1] - spans[1][0])
            points.append(space.frame.world(local))
    return points


def _slope_height(box: Any, point: tuple[float, float, float]) -> float | None:
    """The height of a sloped ceiling's underside over a world point (None: not over it)."""
    normal, origin = box.normal("-z"), box.face_point("-z")
    if abs(normal[2]) < 1e-6:
        return None
    z = origin[2] - (normal[0] * (point[0] - origin[0]) + normal[1] * (point[1] - origin[1])) / normal[2]
    if not box.contains_projection("-z", box.frame.local((point[0], point[1], z)), 1.0):
        return None
    return z


def slope_over(scene: Any, space: Any) -> tuple[FaceRef | None, str]:
    """(the sloped ceiling's underside, "all" | "part") when a slope comes down below the flat ceiling over the space:
    over all of its floor plan or over a part of it; (None, "") when none does."""
    above = space.bound(2, 1)
    if not above.found or above.ref.role != "ceiling":
        return None, ""
    room = above.ref.object
    ceiling = scene.boxes.get((room, "ceiling"))
    if ceiling is None:
        return None, ""
    flat = ceiling.face_point("-z")[2]
    points = _footprint(space)
    best: tuple[int, FaceRef] | None = None
    for (owner, role), box in scene.boxes.items():
        if owner != room or not role.startswith("slope") or "-z" not in box.sides:
            continue
        lower = 0
        for point in points:
            height = _slope_height(box, point)
            if height is not None and height < flat - SLACK:
                lower += 1
        if lower and (best is None or lower > best[0]):
            best = (lower, FaceRef(owner, role, "-z"))
    if best is None:
        return None, ""
    return best[1], "all" if best[0] == len(points) else "part"


def under_slope(space: Any, scene: Any = None) -> bool:
    above = space.bound(2, 1)
    if above.found and above.ref.role.startswith("slope"):
        return True
    return scene is not None and slope_over(scene, space)[0] is not None


def _swap(value: Any, old: FaceRef, new: FaceRef) -> Any:
    if isinstance(value, FaceRef):
        return new if value.base == old else value
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, tuple):
        return tuple(_swap(item, old, new) for item in value)
    names = getattr(value, "__dataclass_fields__", None)
    if not names:
        return value
    changes = {name: _swap(getattr(value, name), old, new) for name in names}
    changes = {name: item for name, item in changes.items() if item is not getattr(value, name)}
    return replace(value, **changes) if changes else value


def onto_slope(spec: BoundPart, scene: Any, space: Any) -> BoundPart | None:
    """The board with its face against the flat ceiling put against the sloped ceiling instead, when the slope comes
    down over all of the space (None: no slope there, or only over a part of the space)."""
    slope, cover = slope_over(scene, space)
    if slope is None or cover != "all":
        return None
    ceiling = FaceRef(slope.object, "ceiling", "-z")
    if not any(ref.base == ceiling for _, ref in spec.references()):
        return None
    return replace(spec, layout=_swap(spec.layout, ceiling, slope), a=_swap(spec.a, ceiling, slope),
                   b=_swap(spec.b, ceiling, slope))


def size_text(space: Any) -> str:
    width, height = space.size(0), space.size(2)
    if width is not None and height is not None:
        return f"{width:g} × {height:g} mm"
    if width is not None:
        return tr("{size} mm wide", size=f"{width:g}")
    if height is not None:
        return tr("{size} mm high", size=f"{height:g}")
    return ""


def words(scene: Any, space: Any) -> str:
    """The card's line: where the space is, its width × height and a sloped ceiling over it."""
    kind = kind_of(scene, space)
    if kind == "front":
        hit = space.hit
        where = tr("In front of {face}", face=name_of(scene, _HitBound(hit))) if hit is not None else ""
    else:
        names = {"left": name_of(scene, space.bound(0, -1)), "right": name_of(scene, space.bound(0, 1))}
        where = tr("Niche between {left} and {right}", **names) if kind == "niche" else tr(
            "Between {left} and {right}", **names)
    bits = [bit for bit in (where, size_text(space)) if bit]
    above = space.bound(2, 1)
    slope, cover = slope_over(scene, space)
    if (above.found and above.ref.role.startswith("slope")) or cover == "all":
        bits.append(tr("under the sloped ceiling"))
    elif cover == "part":
        bits.append(tr("partly under the sloped ceiling"))
    return " · ".join(bits)


class _HitBound:
    """A clicked face seen as a bound (its name the same way)."""

    def __init__(self, hit: Any) -> None:
        self.ref = hit.ref
        self.found = True


__all__ = ["KINDS", "kind_of", "name_of", "onto_slope", "size_text", "slope_over", "under_slope", "words"]
