"""The order the boards of a carcass go together in (December 2026), worked out from what they are joined to.

Pure Python. The assembly guide used to mount the boards stage by stage in a fixed order (the sides, the partitions, the
fixed shelves …). That put an upright standing between two shelves in before the shelves, and a fixed shelf in between
two sides whose bolts and dowels already stood out towards it. Now the order follows from the joints:

1. **Support**: a board goes in only when it touches a board that is already there (the first one lies on the floor;
   so do the boards of the plinth and the bottom as long as nothing else is there).
2. **One way in**: a joint with parts standing out of a board (a Minifix bolt, a dowel, an own connector) is pushed
   together along its axis, so a board with such joints to boards already there must be able to reach all of them in one
   straight move. A shelf between two sides goes onto one side before the other closes it.
3. **Before** pairs given by the caller (a back in grooves before the board that closes the grooves).
4. Between orders that are as good: the fewest steps, then the fewest boards ahead of a board of an earlier stage, then
   from the bottom up and from left to right.

Rules 1 to 3 are weighed, not absolute: some carcasses (shelves on both faces of a partition that also stands on dowels)
cannot be put together in straight moves at all. The order that breaks the rules least is kept, and ``Placing.tight``
names the boards that have to be eased in, so the guide can say so. The fixed boards with the same
neighbours (the fixed shelves of a bay) are one unit of the search, which keeps the ``WIDTH`` best part-built carcasses
at every step (a beam search): the same cabinet always gives the same order; the best one of all is certain only while
there are never more than ``WIDTH`` of them.
"""
from dataclasses import dataclass
from typing import Any, Iterable

WIDTH = 200                     # part-built carcasses kept at every step
TOUCH = 0.6                     # mm: faces this near touch
UNSUPPORTED, TOO_EARLY, TIGHT = 100, 100, 1     # what breaking rule 1, rule 3 and rule 2 costs
PUSHED = ("cam_bolt", "dowel_", "own_connector")        # holes whose connector stands out of the board

Way = tuple[int, int]           # (axis 0 … 2, +1 or -1): the direction a board moves in to its place


@dataclass(frozen=True)
class Placing:
    """One board of the order: its role, its stage, the direction it is pushed in (None: no pushed joint yet) and
    whether it cannot reach all its joints in one straight move."""
    role: str
    stage: str
    way: Way | None = None
    tight: bool = False


def joint_boards(holes: Iterable[Any], boards: dict[str, Any]) -> dict[str, set[str]]:
    """joint -> the boards it joins. A pocket screw drills only one of them: the other is in the joint's name
    (``bottom-left-1``: the bottom, to the left side)."""
    found: dict[str, set[str]] = {}
    for hole in holes:
        if not hole.joint:
            continue
        roles = found.setdefault(hole.joint, set())
        roles.add(hole.role)
        if hole.purpose == "pocket" and hole.joint.startswith(f"{hole.role}-"):
            host = hole.joint[len(hole.role) + 1:].rsplit("-", 1)[0]
            if host in boards:
                roles.add(host)
    return found


def _span(part: Any, axis: int) -> tuple[float, float]:
    return part.position[axis], part.position[axis] + part.size[axis]


def towards(part: Any, other: Any) -> Way | None:
    """The direction from ``part`` to a board it touches with a face or an edge; None when they do not touch."""
    for axis in range(3):
        (low, high), (other_low, other_high) = _span(part, axis), _span(other, axis)
        sign = 1 if abs(other_low - high) <= TOUCH else -1 if abs(other_high - low) <= TOUCH else 0
        if sign and all(min(_span(part, k)[1], _span(other, k)[1]) - max(_span(part, k)[0], _span(other, k)[0]) > TOUCH
                        for k in range(3) if k != axis):
            return axis, sign
    return None


def mounting_order(boards: dict[str, Any], stages: dict[str, str], order: list[str], holes: Iterable[Any],
                   before: Iterable[tuple[str, str]] = (), lying: tuple[str, ...] = ("base", "bottom"),
                   together: tuple[str, ...] = ("fixed",)) -> list[Placing]:
    """The boards of ``stages`` (role -> stage) in the order they are mounted. ``order``: the stages' usual order;
    ``before``: (first, then) pairs; ``lying``: the stages whose boards lie side by side on the floor
    before anything else is there."""
    holes = list(holes)
    ranked = sorted(stages, key=lambda r: (order.index(stages[r]), boards[r].position[2], boards[r].position[0], r))
    ways: dict[str, dict[str, Way]] = {role: {} for role in ranked}     # board -> {board it is pushed onto: direction}
    touching: dict[str, set[str]] = {role: set() for role in ranked}
    needs: dict[str, set[str]] = {role: set() for role in ranked}
    for i, role in enumerate(ranked):
        for other in ranked[i + 1:]:
            if towards(boards[role], boards[other]) is not None:
                touching[role].add(other)
                touching[other].add(role)
    pushed = {hole.joint for hole in holes if hole.joint and hole.purpose.startswith(PUSHED)}
    for joint, members in joint_boards(holes, boards).items():
        pair = [role for role in sorted(members) if role in ways]
        if len(pair) != 2:
            continue
        a, b = pair
        touching[a].add(b)
        touching[b].add(a)
        way = towards(boards[a], boards[b]) if joint in pushed else None
        if way is not None:
            ways[a][b], ways[b][a] = way, (way[0], -way[1])
    for first, then in before:
        if first in ways and then in ways:
            needs[then].add(first)

    # Boards of the ``together`` stages with the same neighbours (the fixed shelves of a bay): one unit of the search.
    alike: dict[tuple, list[str]] = {}
    for role in ranked:
        alike.setdefault((stages[role], "" if stages[role] in together else role, frozenset(ways[role].items()),
                          frozenset(touching[role]), frozenset(needs[role]),
                          frozenset(r for r in ranked if role in needs[r])), []).append(role)
    units = list(alike.values())
    count = len(units)
    unit_of = {role: i for i, unit in enumerate(units) for role in unit}

    def mask(found: Iterable[str]) -> int:
        return sum(1 << i for i in {unit_of[role] for role in found})

    stage_of = [stages[unit[0]] for unit in units]
    unit_ways = [{unit_of[other]: way for other, way in ways[unit[0]].items()} for unit in units]
    unit_touching = [mask(touching[unit[0]]) for unit in units]
    unit_needs = [mask(needs[unit[0]]) for unit in units]
    floor = sum(1 << i for i in range(count) if stage_of[i] in lying)
    earlier = [[j for j in range(count) if order.index(stage_of[j]) < order.index(stage_of[i])] for i in range(count)]

    def bent(i: int, there: int) -> int:
        """How many directions too many the unit's boards would have to move in, with those boards there."""
        return max(len({way for j, way in unit_ways[i].items() if there >> j & 1}) - 1, 0) * len(units[i])

    # (cost, steps, boards ahead of an earlier stage's, the units in order, the units there)
    beam: list[tuple[int, int, int, tuple[int, ...], int]] = [(0, 0, 0, (), 0)]
    for _ in range(count):
        best: dict[tuple[int, str], tuple] = {}
        for cost, steps, astray, done, there in beam:
            last = stage_of[done[-1]] if done else ""
            for i in range(count):
                if there >> i & 1:
                    continue
                now = there | 1 << i
                worse = cost
                if there and unit_touching[i] and not unit_touching[i] & there and now & ~floor:
                    worse += UNSUPPORTED
                if not there and len(units[i]) > 1:         # boards apart from each other: nothing to start with
                    worse += UNSUPPORTED
                if unit_needs[i] & ~there:
                    worse += TOO_EARLY
                # A board not there yet that this one makes impossible to push straight in: counted at once.
                worse += TIGHT * sum(bent(j, now) - bent(j, there) for j in unit_ways[i] if not there >> j & 1)
                ahead = sum(len(units[j]) for j in earlier[i] if not now >> j & 1) * len(units[i])
                found = (worse, steps + (stage_of[i] != last), astray + ahead, (*done, i), now)
                key = (now, stage_of[i])
                if key not in best or found < best[key]:
                    best[key] = found
        # Compared by the fewest steps they can still end with: every stage left takes one.
        beam = sorted(best.values(), key=lambda s: (s[0], s[1] + len({stage_of[i] for i in range(count)
                                                                      if not s[4] >> i & 1} - {stage_of[s[3][-1]]}),
                                                    s[2:]))[:WIDTH]
    result, there = [], set()
    for i in min(beam)[3]:
        reached = sorted({way for other, way in ways[units[i][0]].items() if other in there})
        result += [Placing(role, stage_of[i], reached[0] if len(reached) == 1 else None, len(reached) > 1)
                   for role in units[i]]
        there |= set(units[i])
    return result


__all__ = ["Placing", "joint_boards", "mounting_order", "towards"]
