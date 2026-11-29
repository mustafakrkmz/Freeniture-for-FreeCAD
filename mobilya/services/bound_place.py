"""Where the boards of a bound part stand across their thickness, and moving them (November 2026). Pure Python.

The bound part revision, stage 2: a bound board placed in a cabinet is changed on its own page ("This part"'s place
for it, ``ui.hosted_board``) without going to the bound part page: ▲▼ and a distance in mm for each board, "Equal
gaps" and the number of boards. The specification keeps its faces; only its layout (the thickness direction) changes:

* ``place_of``: each board's clearance from the placing face (mm, from that face to the board's near face), solved
  from the project like every bound part;
* ``moved``: one board moved (or set to a clearance): boards spread with equal gaps become boards at fixed distances
  from the same face (one board: a board on the face with a gap), the others stay where they are;
* ``spread``: the boards shared out with equal gaps again (or so many of them), between the faces around them.

Every result is solved first: a change that cannot be built (a board in another, past a face) raises ValueError with
the reason, so the page says it and nothing is sent.
"""
from dataclasses import dataclass, replace
from typing import Any

from mobilya.domain.bound import pick, relation
from mobilya.domain.bound.geometry import Plane
from mobilya.domain.bound.scene import scene_of
from mobilya.domain.bound.solver import ALIGN_OFFSET, Memory, plane_in, solve
from mobilya.domain.bound.spec import MAX_COUNT, Anchor, BoundPart, Layout
from mobilya.i18n import tr
from mobilya.services import bound as service

STEP = 32.0                     # ▲▼: the 32 mm of the shelf pin rows
MODES = ("spread", "face", "distances")
# The way the boards are counted from the placing face, by the host frame's axis and the direction they go.
WORDS = {(2, 1): "below", (2, -1): "above", (0, 1): "left", (0, -1): "right", (1, 1): "front", (1, -1): "back"}


@dataclass(frozen=True)
class Place:
    mode: str                           # "spread" | "face" | "distances"
    clearances: tuple[float, ...]       # each board (by its copy number): from the placing face to its near face, mm
    word: str                           # where they are counted from: below, above, left, right, front, back
    gap: float = 0.0                    # spread: the clear gap between the boards (and to the faces)
    limits: tuple = ()                  # each board's largest clearance (to the face opposite; None: open)

    @property
    def count(self) -> int:
        return len(self.clearances)

    @property
    def equal(self) -> bool:
        return self.mode == "spread"


def _solved(project: dict | None, model: dict, spec: BoundPart) -> tuple[Any, Any]:
    scene = scene_of(project, without=[model["name"]])
    solution = solve(scene, spec, model["name"], Memory.from_json(model.get("memory")), "", set())
    return scene, solution


def _frame(project: dict | None, model: dict, spec: BoundPart) -> tuple[Any, Any, float, int, int] | None:
    """(scene, solution, the placing face's coordinate, thickness axis, the way the boards go) or None."""
    if spec.layout.mode not in MODES:
        return None
    scene, solution = _solved(project, model, spec)
    if not solution.ok or solution.host is None or "t" not in solution.axes or "t1" not in solution.faces:
        return None
    found = scene.resolve(spec.layout.start.face)
    if isinstance(found, str):
        return None
    try:
        plane = plane_in(solution.host, found.box, found.side)
    except ValueError:
        return None
    axis = solution.axes["t"]
    if not isinstance(plane, Plane) or plane.axis != axis:
        return None
    way = -solution.faces["t1"][1]          # the face t1 looks back towards the placing face
    return scene, solution, plane.coordinate.value, axis, way


def place_of(project: dict | None, model: dict) -> Place | None:
    """Where the boards stand, or None when their place cannot be told this simply (a slanted face, another way of
    placing, a part that cannot be built now)."""
    try:
        spec = service.spec_of(model)
        frame = _frame(project, model, spec)
    except (ValueError, KeyError, TypeError):
        return None
    if frame is None:
        return None
    scene, solution, start, axis, way = frame
    host = solution.host
    clearances, limits = [], []
    for copy in sorted(solution.copies, key=lambda c: c.index):
        low = [float(getattr(v, "value", v)) for v in copy.low]
        high = [float(getattr(v, "value", v)) for v in copy.high]
        near = low[axis] if way > 0 else high[axis]
        clearances.append(round((near - start) * way, 3))
        centre = tuple((a + b) / 2 for a, b in zip(low, high))
        try:
            far = pick.space_around(scene, host.frame.world(centre), host.frame, host.owner).bound(axis, way)
        except ValueError:
            far = None
        limits.append(round((centre[axis] + way * far.distance - start) * way - spec.thickness, 3)
                      if far is not None and far.found else None)
    if not clearances:
        return None
    gap = clearances[0] - spec.layout.start.gap if spec.layout.mode == "spread" else 0.0
    return Place(spec.layout.mode, tuple(clearances), WORDS.get((axis, way), "below"), round(gap, 3), tuple(limits))


def _checked(project: dict | None, model: dict, spec: BoundPart) -> BoundPart:
    scene, solution = _solved(project, model, spec)
    if not solution.ok:
        raise ValueError(solution.problems[0] if solution.problems else tr("It cannot be built now."))
    if solution.overlaps:
        raise ValueError(relation.overlap_text(solution, scene))
    return spec


def at(project: dict | None, model: dict, index: int, value: float) -> BoundPart:
    """Board ``index`` (its copy number from 0) with its clearance from the placing face set to ``value`` mm."""
    place = place_of(project, model)
    if place is None or not 0 <= index < place.count:
        raise ValueError(tr("The place of this board cannot be changed here: use 'Edit its place and joints…'."))
    if value < 0:
        raise ValueError(tr("A board cannot stand behind its placing face."))
    limit = place.limits[index] if index < len(place.limits) else None
    if limit is not None and value > limit + 0.01:
        raise ValueError(tr("At most {limit} mm: the board would run past the face opposite.", limit=f"{limit:g}"))
    spec = service.spec_of(model)
    layout = spec.layout
    clearances = list(place.clearances)
    clearances[index] = float(value)
    align = layout.align if layout.mode != "spread" else "above"
    offset = ALIGN_OFFSET[align] * spec.thickness
    if len(clearances) == 1:
        start = Anchor(layout.start.face, round(clearances[0] - offset, 3))
        new = Layout("face", start, None, align)
    else:
        gap = layout.start.gap
        new = Layout("distances", layout.start, None, align,
                     distances=tuple(round(c - gap - offset, 3) for c in clearances))
    return _checked(project, model, replace(spec, layout=new))


def moved(project: dict | None, model: dict, index: int, delta: float) -> BoundPart:
    """Board ``index`` moved ``delta`` mm away from its placing face (negative: towards it); the last step stops at
    the placing face or at the face opposite."""
    place = place_of(project, model)
    if place is None or not 0 <= index < place.count:
        raise ValueError(tr("The place of this board cannot be changed here: use 'Edit its place and joints…'."))
    value = max(0.0, place.clearances[index] + delta)
    limit = place.limits[index] if index < len(place.limits) else None
    if limit is not None and value > limit:
        value = limit
    return at(project, model, index, value)


def spread(project: dict | None, model: dict, count: int | None = None) -> BoundPart:
    """The boards (or ``count`` of them) shared out with equal gaps between the faces around them."""
    spec = service.spec_of(model)
    count = count or spec.layout.count
    if not 1 <= count <= MAX_COUNT:
        raise ValueError(tr("The number of copies must be 1–{maximum}.", maximum=MAX_COUNT))
    if spec.layout.mode == "spread":
        return _checked(project, model, replace(spec, layout=replace(spec.layout, count=count)))
    scene, solution = _solved(project, model, spec)
    centre = pick.centre_of(solution) if solution.ok else None
    if centre is None or solution.host is None:
        raise ValueError(tr("The bound part cannot be built now, so it cannot be turned."))
    host = solution.host
    space = pick.space_around(scene, centre, host.frame, host.owner)
    proposal = pick.propose(space, pick.kind_of(solution), "spread", count, "", 0.0, spec.thickness, spec.panel,
                            spec.label, None, spec.role)
    return _checked(project, model, replace(spec, layout=proposal.layout))


__all__ = ["MODES", "Place", "STEP", "WORDS", "at", "moved", "place_of", "spread"]
