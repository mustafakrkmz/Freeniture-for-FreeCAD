"""Smart edge banding (November 2026): band the edges people see, leave the hidden ones bare.

Every edge of every board is looked at from outside, straight out of the edge: it is hidden where another board of
the cabinet stands in its way (touching it or farther on), and shows where nothing does. Who stands in the way is
decided by what moves:

- the carcass (sides, top, bottom, shelves, partitions, rails, plinth, fillers) hides only behind carcass boards:
  doors, flaps and drawers open, so they hide nothing of it (a shelf's front edge behind a door is banded);
- a door or a flap moves alone: all four edges show (nothing of the carcass is in front of an edge of an open door);
- a drawer front with its box moves as one: the front hides the box's front edges, the box's own boards hide one
  another, the carcass hides none of it (a pulled-out drawer shows its sides' top edges).

Cabinets standing against this one (``neighbours``: their carcass boards in this cabinet's axes) hide what touches
them: the end of a top beside the next cabinet's top is not banded. Only boards within NEAR of an edge count, so a
cabinet across the room hides nothing.

Then the room: an edge facing the back is against the wall (``wall``; a cabinet without a back is seen from behind by
default), an edge facing down shows only under a hung cabinet (a base cabinet's or a drawer box's underside is never
seen) and never on the floor, and an edge facing up at the top of a cabinet with a worktop lies under it. Fronts are
seen from below too (a door's bottom edge is banded).

An edge shows when at least SHOWN mm of its length is in view: a raw edge showing on part of its length is banded
whole (an L corner's bottom behind its end panel but for the opening). Thin boards (backs, drawer bottoms, a framed door's panel), the
parts of a framed door, bought and bent parts are left as they are. The model bands an edge pair by counts (``band_long``,
``band_short``); a single edge across X or Z can sit at either end (``band_x_end``, ``band_z_end``), a single one
across Y is the front one: a back edge alone (rare: the front hidden, the back seen) is reported, not banded.
"""
from dataclasses import dataclass, replace
import math
import re
from typing import Iterable

from mobilya.domain.cabinet import FRAME_ROLE, Cabinet, CabinetPart

TOUCH = 0.5                 # mm: boards closer than this touch
NEAR = 3.0                  # mm: how close another cabinet's board must be to hide an edge
SHOWN = 30.0                # mm: an edge shows (and is banded whole) when this much of its length is in view
THIN = 10.0                 # mm: thinner boards get no band (backs, drawer bottoms, panels)
STEP = 5.0                  # mm between the points looked from along an edge (at least 24, at most 400)
ACROSS = 3                  # points across its thickness
DRAWER_PART = re.compile(r"_(face|side_l|side_r|front|back|bottom)$")


@dataclass(frozen=True)
class PartBands:
    """What smart banding finds on one board."""
    role: str
    name: str
    shown: tuple                # (axis, "min"|"max") of the edges in view
    hidden: tuple               # (axis, end, why) of the others
    long: int                   # banded edges along the cut length / width (the model's counts)
    short: int
    x_end: str | None = None    # where a single edge across X / Z sits
    z_end: str | None = None
    left_out: tuple = ()        # edges in view the model cannot band alone (a back edge without the front one)


def _box(part: CabinetPart) -> tuple[list[float], list[float]]:
    return list(part.position), [p + s for p, s in zip(part.position, part.size)]


def units(parts: Iterable[CabinetPart]) -> dict[str, str]:
    """What moves with what: "" for the carcass, the door's role for a door, the drawer for a drawer's front and
    box."""
    parts = list(parts)
    drawers = {DRAWER_PART.sub("", p.role) for p in parts if p.role.endswith("_face")}
    result = {}
    for part in parts:
        if part.group == "front" and part.role.endswith("_face"):
            result[part.role] = DRAWER_PART.sub("", part.role)
        elif part.group == "front":
            frame = FRAME_ROLE.fullmatch(part.role)
            result[part.role] = frame.group(1) if frame else part.role
        elif part.group == "drawer":
            stem = DRAWER_PART.sub("", part.role)
            result[part.role] = stem if stem in drawers else next(
                (d for d in sorted(drawers, key=len, reverse=True) if part.role.startswith(d + "_")), part.role)
        else:
            result[part.role] = ""
    return result


def skipped(part: CabinetPart) -> bool:
    """Boards smart banding leaves as they are."""
    return (part.size["XYZ".index(part.thickness_axis)] < THIN or part.group == "back" or part.bought
            or bool(FRAME_ROLE.fullmatch(part.role)) or bool(part.bends) or part.arc is not None)


Box = tuple                 # ((x, y, z) low, (x, y, z) high, near only)


def _seen(part: CabinetPart, axis: int, end: str, blockers: list) -> float:
    """How much of an edge's length is in view (mm): the points of its face from which a straight look outwards meets
    no board; a point counts along the edge when one across the thickness is free."""
    low, high = _box(part)
    face = high[axis] if end == "max" else low[axis]
    u, v = (a for a in range(3) if a != axis)
    rects = []
    for other in blockers:
        o_low, o_high, near = other if isinstance(other, tuple) else (*_box(other), False)
        if near and not (o_low[axis] <= face + NEAR if end == "max" else o_high[axis] >= face - NEAR):
            continue
        # a board reaching out past the face (touching it, farther on, or the face in its groove) is in the way
        if not (o_high[axis] > face + 0.01 if end == "max" else o_low[axis] < face - 0.01):
            continue
        if min(o_high[u], high[u]) - max(o_low[u], low[u]) <= TOUCH or \
                min(o_high[v], high[v]) - max(o_low[v], low[v]) <= TOUCH:
            continue
        rects.append((o_low[u], o_high[u], o_low[v], o_high[v]))
    if high[u] - low[u] < high[v] - low[v]:          # u along the edge, v across its thickness
        u, v = v, u
        rects = [(c, d, a, b) for a, b, c, d in rects]
    length = high[u] - low[u]
    if not rects:
        return length
    count = max(24, min(400, int(length / STEP)))
    free = 0
    for i in range(count):
        pu = low[u] + (i + 0.5) * length / count
        free += any(not any(a <= pu <= b and c <= pv <= d for a, b, c, d in rects)
                    for pv in (low[v] + (j + 0.5) * (high[v] - low[v]) / ACROSS for j in range(ACROSS)))
    return free * length / count


def plan(cabinet: Cabinet, wall: bool | None = None, neighbours: Iterable[Box] = ()) -> list[PartBands]:
    """The edges in view of every board smart banding bands (``wall``: the back stands against a wall; None: unless
    the cabinet has no back; ``neighbours``: the boards of the cabinets beside it, ``neighbour_boxes``)."""
    neighbours = [(low, high, True) for low, high, *_ in neighbours]
    parts = list(cabinet.parts())
    if wall is None:
        wall = cabinet.back_type != "none"
    moves = units(parts)
    lowest = min((p.position[2] for p in parts), default=0.0)
    highest = max((p.position[2] + p.size[2] for p in parts), default=0.0)
    found = []
    for part in parts:
        if skipped(part):
            continue
        unit = moves[part.role]
        front = part.group == "front"
        drawer_box = part.group == "drawer"
        blockers = [p for p in parts if p.role != part.role and moves[p.role] == unit] +             (neighbours if not unit else [])
        low, high = _box(part)
        shown, hidden = [], []
        for axis in (a for a in "XYZ" if a != part.thickness_axis):
            index = "XYZ".index(axis)
            for end in ("min", "max"):
                face = high[index] if end == "max" else low[index]
                why = ""
                if axis == "Y" and end == "max" and wall and not front:
                    why = "wall"
                elif axis == "Z" and end == "min" and face <= lowest + TOUCH and not cabinet.hung:
                    why = "floor"
                elif axis == "Z" and end == "min" and not front and (drawer_box or not cabinet.hung):
                    why = "under"
                elif axis == "Z" and end == "max" and not front and not drawer_box and \
                        cabinet.worktop_thickness and face >= highest - TOUCH:
                    why = "worktop"
                elif _seen(part, index, end, blockers) < SHOWN:
                    why = "drawer" if drawer_box and any(
                        p.group == "front" for p in blockers if _seen(part, index, end, [p]) < SHOWN) else "covered"
                (hidden.append((axis, end, why)) if why else shown.append((axis, end)))
        found.append(_counts(part, tuple(shown), tuple(hidden)))
    return found


def neighbour_boxes(model: dict, models: Iterable[dict]) -> list[Box]:
    """The carcass boards of the project's other cabinets in this cabinet's own axes (placements turned by multiples
    of 90° only; a cabinet standing at another angle is left out)."""
    here = model.get("placement") or {}
    turn = float(here.get("rotation", 0.0))
    result = []
    for other in models:
        if other is model or other.get("name") == model.get("name"):
            continue
        there = other.get("placement") or {}
        quarters = (float(there.get("rotation", 0.0)) - turn) / 90.0
        if abs(quarters - round(quarters)) > 1e-6:
            continue
        try:
            cabinet = Cabinet.of(other["parameters"])
        except (KeyError, TypeError, ValueError):
            continue
        for part in cabinet.parts():
            if part.group in ("front", "drawer"):
                continue
            low, high = _box(part)
            corners = [_into(_out((x, y, z), there), here) for x in (low[0], high[0]) for y in (low[1], high[1])
                       for z in (low[2], high[2])]
            result.append((tuple(min(c[i] for c in corners) for i in range(3)),
                           tuple(max(c[i] for c in corners) for i in range(3))))
    return result


def _out(point: tuple, placement: dict) -> tuple:
    """A cabinet's point in the project's axes."""
    angle = math.radians(float(placement.get("rotation", 0.0)))
    x, y, z = point
    return (x * math.cos(angle) - y * math.sin(angle) + float(placement.get("x", 0.0)),
            x * math.sin(angle) + y * math.cos(angle) + float(placement.get("y", 0.0)),
            z + float(placement.get("z", 0.0)))


def _into(point: tuple, placement: dict) -> tuple:
    """A project point in a cabinet's own axes."""
    angle = math.radians(float(placement.get("rotation", 0.0)))
    x, y = point[0] - float(placement.get("x", 0.0)), point[1] - float(placement.get("y", 0.0))
    return (round(x * math.cos(angle) + y * math.sin(angle), 6), round(-x * math.sin(angle) + y * math.cos(angle), 6),
            round(point[2] - float(placement.get("z", 0.0)), 6))


def _counts(part: CabinetPart, shown: tuple, hidden: tuple) -> PartBands:
    """The model's counts for these edges: an edge along the length lies at an end of the width axis."""
    (length_axis, _), (width_axis, _) = part.plane_axes()
    counts, ends, left_out = {}, {}, []
    for axis in (length_axis, width_axis):
        at = [end for a, end in shown if a == axis]
        if len(at) == 1 and axis == "Y" and at[0] == "max":           # a back edge alone: the model bands the front
            left_out.append((axis, "max"))
            at = []
        counts[axis] = len(at)
        if len(at) == 1 and axis in "XZ":
            ends[axis] = at[0]
    return PartBands(part.role, part.display_name or part.name, shown, hidden, counts[width_axis],
                     counts[length_axis], ends.get("X"), ends.get("Z"), tuple(left_out))


def changes(cabinet: Cabinet, plans: Iterable[PartBands]) -> list[tuple]:
    """The part exceptions that band these edges: none where the rule already bands them so (an exception the rule
    makes anyway is taken off, so the part is not marked as changed)."""
    rule = {p.role: p for p in replace(cabinet, overrides=()).parts()}
    now = {p.role: p for p in cabinet.parts()}
    result = []
    for found in plans:
        base, part = rule.get(found.role), now.get(found.role)
        if part is None:
            continue
        counts = base.band_counts if base is not None else (None, None)
        result += [(found.role, "band_long", None if found.long == counts[0] else found.long),
                   (found.role, "band_short", None if found.short == counts[1] else found.short)]
        for key, value in (("band_x_end", found.x_end), ("band_z_end", found.z_end)):
            ruled = getattr(base, key) if base is not None else None
            if value is not None and value != ruled:
                result.append((found.role, key, value))
            elif key in _own_keys(cabinet, found.role):
                result.append((found.role, key, None))
    return [change for change in result if change[2] is not None or change[1] in _own_keys(cabinet, change[0])]


def _own_keys(cabinet: Cabinet, role: str) -> set[str]:
    return {o.key for o in cabinet.overrides if o.role == role}


def summary(plans: list[PartBands]) -> tuple[int, int, int]:
    """(boards, edges banded, edges left bare)."""
    return len(plans), sum(p.long + p.short for p in plans), sum(len(p.hidden) for p in plans)
