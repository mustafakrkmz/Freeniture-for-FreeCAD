"""How the cabinet lies while it is put together (version 5 of the assembly rules, December 2026).

Pure Python. The guide used to say only once, at the back, that the cabinet is laid down. Read by hand, guides of every
cabinet lacked it: a back of two metres slid in from above needs a ceiling of four, long shelves hang on one side until
the other is there, screws come up through a bottom that stands on the floor. Now every step has a posture, found from
the geometry and the joints:

1. **Nails** are driven downwards: the face a back is nailed to looks up (``WRONG`` otherwise).
2. **Room above**: a board slid into grooves along its whole length needs the height of the carcass and its own length;
   more than ``CEILING`` is not there (``WRONG``).
3. **Carried**: a board rests on the floor, stands on a board under it, is held from two sides, or is joined so that it
   reaches out no more than ``REACH`` (a side against the end of a shelf). One that reaches farther out from a single
   side hangs on its connectors (``POOR``), unless it is as light as ``LIGHT``.
4. **Steady**: the weight stays over what stands on the floor (``POOR``).
5. **Downwards or sideways, not up**: no board is pushed up from below, where the cabinet lies (``WRONG``), and a screw
   turned from below has ``TOOL_ROOM`` under it (``POOR``).
6. **Few turns**: a turn (of more than one board) costs less than one poor step, more than any preference (``TURN``).
7. After the carcass and its back the cabinet stands upright: loose shelves, drawers and doors are fitted and adjusted
   as they will hang.

The sequence of postures with the least cost is worked out over all the steps (dynamic programming, exact). Equal ones:
on the front or the back first, then upright (it is stood up as late as it can be), then on a side, upside down last. What no posture cures is said in the
step: the boards that have to be propped until the next one holds them.
"""
from dataclasses import dataclass
from typing import Any, Iterable

from mobilya.services.assembly_order import towards

CEILING = 2400.0            # mm: the height a board can be lifted to in a room
REACH = 300.0               # mm: a board reaching farther out from its only neighbour is held or propped
LIGHT = 1.5                 # kg: a board no heavier (a rail) is held by its own connectors meanwhile
TOOL_ROOM = 250.0           # mm: a screwdriver with its bit and the hand under a screw
ON_FLOOR = 3.0              # mm: an edge this near the floor rests on it
STEADY = 0.1                # what it stands on is at least this share of its height wide
WRONG, POOR, TURN = 100.0, 10.0, 3.0
Vector = tuple[int, int, int]
# posture -> the cabinet's own direction that looks up; the front is at the low end of Y
UP: dict[str, Vector] = {"upright": (0, 0, 1), "front": (0, 1, 0), "back": (0, -1, 0), "left": (1, 0, 0),
                         "right": (-1, 0, 0), "head": (0, 0, -1)}
PREFERENCE = {"upright": 0.015, "front": 0.01, "back": 0.01, "left": 0.02, "right": 0.02, "head": 0.03}
DRIVEN = ("confirmat_through", "cam_housing", "cabineo_pocket")     # holes whose screw or cam is turned at their face


@dataclass(frozen=True)
class Work:
    """One step as the postures see it."""
    new: tuple[str, ...] = ()                       # boards fitted now, one by one
    group: tuple[str, ...] = ()                     # boards fitted now as one
    ways: tuple[tuple[str, tuple[int, int]], ...] = ()      # (role, (axis, sign)): the way a board is pushed in
    joints: frozenset[str] = frozenset()
    nailed: tuple[tuple[int, int], ...] = ()        # (axis, sign): the faces nailed in the step look this way
    slid: str = ""                                  # a board slid into grooves along its whole length
    under: tuple[str, ...] = ()                     # boards fittings are screwed under in the step, once in place
    upright: bool = False                           # only upright
    aside: bool = False                             # put together beside the cabinet: a posture of its own


@dataclass(frozen=True)
class Posture:
    name: str
    turned: bool                        # not the posture of the step before
    propped: tuple[str, ...] = ()       # boards nothing carries yet, fitted in this step
    wrong: tuple[str, ...] = ()         # what is still wrong or poor in it: "nails", "ceiling", "push", "screws",
    #                                     "steady", "hangs"


Box = tuple[tuple[float, float, float], tuple[float, float, float]]


def outward(boards: dict[str, Any], role: str) -> tuple[int, int]:
    """The way a back looks away from the cabinet: across its thickness, from the middle of all the boards."""
    part = boards[role]
    axis = min(range(3), key=lambda k: part.size[k])
    middle = (min(p.position[axis] for p in boards.values()) +
              max(p.position[axis] + p.size[axis] for p in boards.values())) / 2
    return axis, 1 if part.position[axis] + part.size[axis] / 2 >= middle else -1


def postures(boards: dict[str, Any], works: list[Work], holes: Iterable[Any], pairs: Iterable[frozenset[str]],
             weight: dict[str, float], standing: Iterable[tuple[str, Box]] = (),
             held: Iterable[str] = ()) -> list[Posture]:
    """The posture of every step. ``pairs``: the boards joined to each other; ``standing``: (host, box) of the legs;
    ``held``: the boards held all round once they are fitted (a back)."""
    of = _Body(boards, list(holes), set(pairs), weight, list(standing), set(held))
    result: list[Posture | None] = [None] * len(works)
    there: list[tuple[str, ...]] = []
    alone: set[int] = set()                         # steps with at most one board there: turned without counting
    main: list[tuple[int, dict[str, tuple[float, tuple[str, ...], tuple[str, ...]]]]] = []
    for index, work in enumerate(works):
        if work.aside:
            found = {name: of.weigh(work, [], name) for name in UP}
            name = min(UP, key=lambda n: (found[n][0] + PREFERENCE[n], list(UP).index(n)))
            result[index] = Posture(name, True, found[name][1], found[name][2])
            continue
        if sum(map(len, there)) < 2:
            alone.add(index)
        main.append((index, {name: of.weigh(work, there, name) for name in (("upright",) if work.upright else UP)}))
        there += [work.group] if work.group else []
        there += [(role,) for role in work.new]
    # The cheapest sequence: for every posture of a step, the best one before it.
    best: dict[str, tuple[float, tuple[str, ...]]] = {"": (0.0, ())}
    for index, costs in main:
        turn = 0.0 if index in alone else TURN
        best = {name: min((cost + costs[name][0] + PREFERENCE[name] + (turn if before not in ("", name) else 0.0),
                           tuple(path) + (name,)) for before, (cost, path) in best.items()) for name in costs}
    names = min(best.values())[1] if main else ()
    last = ""
    for (index, costs), name in zip(main, names):
        result[index] = Posture(name, name != last, costs[name][1], costs[name][2])
        last = name
    return [posture for posture in result if posture is not None]


class _Body:
    """The boards and what joins them, weighed in a posture."""

    def __init__(self, boards, holes, pairs, weight, standing, held):
        self.held = held
        self.boards, self.pairs, self.weight, self.standing = boards, pairs, weight, standing
        self.driven: dict[str, list[tuple[str, tuple[float, ...], tuple[int, int]]]] = {}
        for hole in holes:
            if hole.joint and hole.role in boards and hole.purpose.startswith(DRIVEN):
                face = "XYZ".index(hole.face[0]), 1 if hole.face.endswith("+") else -1
                place = tuple(p + o for p, o in zip(boards[hole.role].position, hole.origin))
                self.driven.setdefault(hole.joint, []).append((hole.role, place, face))
        self.next: dict[str, dict[str, tuple[int, int] | None]] = {role: {} for role in boards}
        roles = list(boards)
        for i, role in enumerate(roles):
            for other in roles[i + 1:]:
                way = towards(boards[role], boards[other])
                if way is not None or frozenset((role, other)) in pairs:
                    self.next[role][other] = way
                    self.next[other][role] = None if way is None else (way[0], -way[1])

    def box(self, role: str) -> Box:
        part = self.boards[role]
        return tuple(part.position), tuple(p + s for p, s in zip(part.position, part.size))

    def weigh(self, work: Work, there: list[tuple[str, ...]], name: str) -> tuple[float, tuple[str, ...], tuple[str, ...]]:
        """(cost, the new boards nothing carries, what is wrong) of doing the step in the posture."""
        up = UP[name]
        axis = next(k for k in range(3) if up[k])
        sign = up[axis]
        if work.upright:
            return 0.0, (), ()
        units = [*there, *([work.group] if work.group else []), *((role,) for role in work.new)]
        here = {role for unit in units for role in unit}
        if not here:
            return 0.0, (), ()
        legs = [box for host, box in self.standing if host in here]
        boxes = {role: self.box(role) for role in here}

        def low(box: Box) -> float:
            return box[0][axis] if sign > 0 else -box[1][axis]

        def high(box: Box) -> float:
            return box[1][axis] if sign > 0 else -box[0][axis]
        floor = min(low(box) for box in [*boxes.values(), *legs])
        wrong: list[str] = []
        cost = 0.0
        if any((k, s) != (axis, sign) for k, s in work.nailed):
            wrong.append("nails")
            cost += WRONG
        if work.slid:
            slid = boxes[work.slid]
            way = dict(work.ways).get(work.slid)
            length = slid[1][axis] - slid[0][axis]
            if way is not None and way[0] == axis:
                top = max(high(box) for role, box in boxes.items() if role != work.slid) - floor
                if way[1] == sign or top + length > CEILING:
                    wrong.append("ceiling")
                    cost += WRONG
        if any(way == (axis, sign) for role, way in work.ways if role != work.slid):
            wrong.append("push")
            cost += WRONG
        if self._no_room(work, boxes, axis, sign, floor, low, high):
            wrong.append("screws")
            cost += POOR
        feet = [box for box in [*boxes.values(), *legs] if low(box) - floor <= ON_FLOOR]
        if not self._steady(boxes, feet, axis, sign, floor, high):
            wrong.append("steady")
            cost += POOR
        hanging = self._hanging(units, boxes, legs, axis, sign, floor, low)
        if hanging:
            wrong.append("hangs")
            cost += POOR + sum(len(unit) for unit in hanging) / 10
        fresh = {*work.new, *work.group}
        return cost, tuple(role for unit in hanging for role in unit if role in fresh), tuple(wrong)

    def _no_room(self, work, boxes, axis, sign, floor, low, high) -> bool:
        """Whether a screw of the step is turned from below with a board or the floor too near under it."""
        spots = [spot for joint in work.joints for spot in self.driven.get(joint, ()) if spot[0] in boxes]
        for role in work.under:         # legs screwed under a board already lying on others
            middle = tuple((a + b) / 2 for a, b in zip(*boxes[role]))
            spots.append((role, tuple(boxes[role][0][k] if k == 2 else middle[k] for k in range(3)), (2, -1)))
        for role, place, face in spots:
            if face != (axis, -sign):
                continue
            at = place[axis] * sign
            below = max([high(box) for other, box in boxes.items() if other != role and high(box) <= at + 1 and
                         all(box[0][k] - 1 <= place[k] <= box[1][k] + 1 for k in range(3) if k != axis)] + [floor])
            if at - below < TOOL_ROOM:
                return True
        return False

    def _steady(self, boxes, feet, axis, sign, floor, high) -> bool:
        mass = {role: max(self.weight.get(role, 0.0), 0.01) for role in boxes}
        whole = sum(mass.values())
        tall = max(high(box) for box in boxes.values()) - floor
        for k in (k for k in range(3) if k != axis):
            first, last = min(box[0][k] for box in feet), max(box[1][k] for box in feet)
            centre = sum(mass[role] * (box[0][k] + box[1][k]) / 2 for role, box in boxes.items()) / whole
            if not first <= centre <= last or last - first < STEADY * tall:
                return False
        return True

    def _hanging(self, units, boxes, legs, axis, sign, floor, low) -> list[tuple[str, ...]]:
        """The boards (or groups fitted as one) that neither rest on something nor are held from two sides."""
        hosts = {host for host, box in self.standing if host in boxes and low(box) - floor <= ON_FLOOR}
        carried = {i for i, unit in enumerate(units)
                   if any(low(boxes[role]) - floor <= ON_FLOOR or role in hosts | self.held for role in unit)}
        unit_of = {role: i for i, unit in enumerate(units) for role in unit}

        def reaches(i: int, k: int) -> float:
            return max(boxes[r][1][k] for r in units[i]) - min(boxes[r][0][k] for r in units[i])

        def reached(i: int, only: set[int] | None) -> set:
            return {way for role in units[i] for other, way in self.next[role].items()
                    if other in unit_of and unit_of[other] != i and (only is None or unit_of[other] in only)}
        grown = True
        while grown:
            grown = False
            for i in range(len(units)):
                if i in carried:
                    continue
                ways = reached(i, carried)
                if (axis, -sign) in ways or None in ways or len({w for w in ways if w[0] != axis}) > 1 \
                        or any(reaches(i, way[0]) <= REACH for way in ways):
                    carried.add(i)
                    grown = True
        found = []
        for i, unit in enumerate(units):
            if i in carried or 0 < sum(self.weight.get(role, 0.0) for role in unit) <= LIGHT:
                continue
            along = {way[0] for way in reached(i, carried) or reached(i, None) if way is not None} or {0, 1, 2}
            if min(reaches(i, k) for k in along) > REACH:
                found.append(unit)
        return found


__all__ = ["CEILING", "LIGHT", "POOR", "REACH", "TOOL_ROOM", "TURN", "UP", "WRONG", "Posture", "Work", "outward", "postures"]
