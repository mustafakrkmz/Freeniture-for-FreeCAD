"""The order the boards of a carcass go together in (December 2026), worked out from what they are joined to.

Pure Python. The assembly guide used to mount the boards stage by stage in a fixed order (the sides, the partitions, the
fixed shelves …). That put an upright standing between two shelves in before the shelves, and a fixed shelf in between
two sides whose bolts and dowels already stood out towards it. Now the order follows from the joints:

1. **Support**: a board goes in only when it touches a board that is already there (the first one lies on the floor;
   so do the boards of the plinth and the bottom as long as nothing else is there).
2. **One way in**: a joint with parts standing out of a board (a Minifix bolt, a dowel, an own connector) is pushed
   together along its axis, so a board with such joints to boards already there must be able to reach all of them in one
   straight move. A shelf between two sides goes onto one side before the other closes it.
   It needs room to move, too (version 4): no board may stand right behind it, however that one is joined.
3. **Before** pairs given by the caller (a back in grooves before the board that closes the grooves).
4. **From a side**: the work starts with a side the plinth or the bottom is fixed to, and those go on it next (the
   owner's rule, as printed guides do it); without such a side it starts with the plinth or the bottom.
5. Between orders that are as good: the fewest steps, then the fewest boards ahead of a board of an earlier stage, then
   from the bottom up and from left to right.

**Groups put together aside** (the owner's order, version 3 of the rules): a board standing on dowels between two others
(an upright between two shelves, the shelves between two partitions) cannot go in once both are fixed to the carcass.
Such a board and the two it stands between, joined along one axis, are put together beside the cabinet and go in as one,
like a drawer. The groups are found in the joints; one is made only when no order without it keeps all the rules.

Rules 1 to 4 are weighed, not absolute: some carcasses cannot be put together in straight moves at all. The order that
breaks the rules least is kept, and ``Placing.tight`` names the boards that have to be eased in, so the guide can say
so. The fixed boards with the same neighbours (the fixed shelves of a bay) are one unit of the search, which keeps the
``WIDTH`` best part-built carcasses at every step (a beam search): the same cabinet always gives the same order; the
best one of all is certain only while there are never more than ``WIDTH`` of them.
"""
from dataclasses import dataclass
from typing import Any, Iterable

WIDTH = 200                     # part-built carcasses kept at every step
TOUCH = 0.6                     # mm: faces this near touch
UNSUPPORTED, TOO_EARLY, TIGHT, OTHER_START = 1000, 1000, 10, 1      # what breaking rules 1, 3, 2 and 4 costs
CHAINS = 20                     # groups tried along one axis
TRIAL_WIDTHS = (8, 40, WIDTH)   # part-built carcasses kept while the groups are tried; wider when none of them helps
REMEMBERED = 64                 # orders kept: a guide shown again, its notes and its PDF do not search again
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
    group: tuple[str, ...] = ()     # the boards put together aside and fitted as one with this board, in their order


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
                   standing: tuple[str, ...] = ("sides",),
                   together: tuple[str, ...] = ("fixed",)) -> list[Placing]:
    """The boards of ``stages`` (role -> stage) in the order they are mounted. ``order``: the stages' usual order;
    ``before``: (first, then) pairs; ``lying``: the stages whose boards lie side by side on the floor
    before anything else is there. The last orders are remembered: a wide open bookcase takes seconds to search."""
    holes, before = list(holes), list(before)
    key = (tuple((role, tuple(boards[role].position), tuple(boards[role].size)) for role in boards),
           tuple(stages.items()), tuple(order), tuple((h.joint, h.role, h.purpose) for h in holes), tuple(before),
           lying, standing, together)
    found = _orders.pop(key, None)
    if found is None:
        found = tuple(_mounting_order(boards, stages, order, holes, before, lying, standing, together))
        while len(_orders) >= REMEMBERED:
            _orders.pop(next(iter(_orders)))
    _orders[key] = found                                # the newest last
    return list(found)


_orders: dict[tuple, tuple[Placing, ...]] = {}


def _mounting_order(boards: dict[str, Any], stages: dict[str, str], order: list[str], holes: list[Any],
                    before: list[tuple[str, str]], lying: tuple[str, ...], standing: tuple[str, ...],
                    together: tuple[str, ...]) -> list[Placing]:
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

    relations = _Relations(boards, stages, order, ranked, ways, touching, needs, lying, standing, together)
    groups: list[tuple[str, ...]] = []
    best = _search(relations, groups)
    chains = _chains(relations)
    trial = 0                       # version 5: a group is given up only when the full width does not find its use
    while best[0][0] and trial < len(TRIAL_WIDTHS):     # a rule is broken: one group more (or one longer) put aside
        tried = []
        enough = best[0][0]         # a trial has to do better than this, or at least as well as the best trial so far
        eased = {placing.role for placing in _placings(relations, best[1]) if placing.tight}
        for chain in chains:
            if trial and not eased & set(chain):        # the wide trials take long: only for the boards in trouble
                continue
            joined = [g for g in groups if set(g) & set(chain)]
            if any(set(chain) <= set(g) for g in joined) or any(not set(g) <= set(chain) for g in joined):
                continue
            now = [g for g in groups if g not in joined] + [chain]
            search = _search(relations, now, TRIAL_WIDTHS[trial], enough)
            if search is None:
                continue
            enough = min(enough, search[0][0] + 1)
            tried.append((search, len(now), len(chain), chain, now))
        found = min(tried, key=lambda c: (c[0][0][0], c[1], c[0][0][1:], c[2], c[3]), default=None)
        if found is None or found[0][0][0] >= best[0][0]:
            trial += 1
            continue
        full = found[0] if TRIAL_WIDTHS[trial] == WIDTH else _search(relations, found[4], WIDTH, found[0][0][0] + 1)
        best, groups = min(found[0], full or found[0], key=lambda s: s[0]), found[4]

    return _placings(relations, best[1])


def _placings(of: "_Relations", units: list[tuple[list[str], bool]]) -> list[Placing]:
    """The order found by the search, board by board."""
    ways, stages = of.ways, of.stages
    result: list[Placing] = []
    there: set[str] = set()
    for unit, grouped in units:
        shut = _shut(of, unit if grouped else unit[:1], there)
        reached = sorted({way for role in unit for other, way in ways[role].items() if other in there} if grouped else
                         {way for other, way in ways[unit[0]].items() if other in there})
        result += [Placing(role, stages[role], reached[0] if len(reached) == 1 else None, len(reached) > 1 or shut,
                           tuple(unit) if grouped else ()) for role in unit]
        there |= set(unit)
    return result


@dataclass(frozen=True)
class _Relations:
    """What the search knows of the boards."""
    boards: dict[str, Any]
    stages: dict[str, str]
    order: list[str]
    ranked: list[str]                       # the boards in the usual order
    ways: dict[str, dict[str, Way]]         # board -> {board it is pushed onto: direction}
    touching: dict[str, set[str]]
    needs: dict[str, set[str]]              # board -> the boards that have to be there before
    lying: tuple[str, ...]
    standing: tuple[str, ...]
    together: tuple[str, ...]


def _shut(of: _Relations, unit: list[str], there: set[str]) -> bool:
    """Whether a board already there stands right behind the unit, against the way its joints let it move in (version 4
    of the rules): a shelf dowelled to the partition has no room to slide on once the side it is screwed to is there."""
    ways = {way for role in unit for other, way in of.ways[role].items() if other in there}
    return any(towards(of.boards[role], of.boards[other]) == (axis, -sign) for axis, sign in ways
               for role in unit for other in of.touching[role] if other in there and other not in of.ways[role])


def _chains(of: _Relations) -> list[tuple[str, ...]]:
    """The groups that can be put together aside: boards pushed together along one axis, each chain from one board to
    the next with everything between them; never a board that lies on the floor. In order along the axis."""
    found: list[tuple[str, ...]] = []
    for axis in range(3):
        links: set[frozenset[str]] = set()
        for role in of.ranked:
            low = [o for o, way in of.ways[role].items() if way == (axis, -1)]
            high = [o for o, way in of.ways[role].items() if way == (axis, 1)]
            for first in low:
                for last in high:
                    links.add(frozenset({first, last} | {r for r in of.ranked if
                                                         of.ways[r].get(first) == (axis, -1) and
                                                         of.ways[r].get(last) == (axis, 1)}))
        links = {link for link in links if not any(of.stages[r] in of.lying for r in link)}
        known = sorted(links, key=lambda link: (len(link), sorted(link)))
        chains = list(known)
        for chain in chains:                # joined end to end: longer ones (the list grows while it is read)
            for link in known:
                longer = chain | link
                if chain & link and longer not in chains and len(chains) < CHAINS:
                    chains.append(longer)
        for chain in chains:
            if all(way[0] == axis for r in chain for o, way in of.ways[r].items() if o in chain):
                found.append(tuple(sorted(chain, key=lambda r: (round(of.boards[r].position[axis], 1),
                                                                of.boards[r].position[2], r))))
    return found


def _search(of: _Relations, groups: list[tuple[str, ...]],
            width: int = WIDTH, below: int | None = None) -> Any:
    """((cost, steps, boards ahead of an earlier stage's), [(boards, put together aside)]) of the best order found with
    those groups. ``below``: only an order that costs less is wanted (None when there is none). An order's cost only
    grows, and the beam keeps the cheapest first, so leaving the others out early changes no order that is found."""
    stages, ways = of.stages, of.ways
    grouped = {role: group for group in groups for role in group}
    # Boards of the ``together`` stages with the same neighbours (the fixed shelves of a bay): one unit of the search.
    alike: dict[Any, list[str]] = {}
    for role in of.ranked:
        key = grouped.get(role) or (stages[role], "" if stages[role] in of.together else role,
                                    frozenset(ways[role].items()), frozenset(of.touching[role]),
                                    frozenset(of.needs[role]), frozenset(r for r in of.ranked if role in of.needs[r]))
        alike.setdefault(key, []).append(role)
    units = [list(grouped.get(unit[0], unit)) for unit in alike.values()]
    count = len(units)
    unit_of = {role: i for i, unit in enumerate(units) for role in unit}
    aside = [unit[0] in grouped for unit in units]
    rank = [min(of.order.index(stages[role]) for role in unit) for unit in units]
    stage_of = [f"group {i}" if aside[i] else stages[unit[0]] for i, unit in enumerate(units)]

    def mask(i: int, found: dict[str, Any]) -> int:
        return sum(1 << j for j in {unit_of[other] for role in units[i] for other in found[role]} if j != i)

    unit_ways: list[dict[int, set[Way]]] = []
    for i, unit in enumerate(units):
        unit_ways.append({})
        for role in unit if aside[i] else unit[:1]:
            for other, way in ways[role].items():
                if unit_of[other] != i:
                    unit_ways[i].setdefault(unit_of[other], set()).add(way)
    walls: list[dict[int, set[Way]]] = []       # the boards it touches without being pushed onto them, and where
    for i, unit in enumerate(units):
        walls.append({})
        for role in unit if aside[i] else unit[:1]:
            for other in of.touching[role]:
                way = towards(of.boards[role], of.boards[other])
                if unit_of[other] != i and other not in ways[role] and way is not None:
                    walls[i].setdefault(unit_of[other], set()).add(way)
    beside = [sorted({*unit_ways[i], *walls[i]}) for i in range(count)]
    unit_touching = [mask(i, of.touching) for i in range(count)]
    unit_needs = [mask(i, of.needs) for i in range(count)]
    lying = sum(1 << i for i in range(count) if stage_of[i] in of.lying)
    start = sum(1 << i for i in range(count) if stage_of[i] in of.standing and unit_touching[i] & lying)
    # Lying side by side on the floor, joined to nothing yet: only the boards that are not joined to a side.
    floor = sum(1 << i for i in range(count) if lying >> i & 1 and not unit_touching[i] & start)
    start = start or lying
    earlier = [[j for j in range(count) if rank[j] < rank[i]] for i in range(count)]

    near = [sum(1 << j for j in beside[i]) for i in range(count)]
    known_bent: dict[tuple[int, int], int] = {}         # only the units beside it count: the same few cases come again

    def bent(i: int, there: int) -> int:
        """How many directions too many the unit's boards would have to move in, with those boards there; one more when
        a board right behind them leaves no room to move."""
        key = (i, there & near[i])
        found = known_bent.get(key)
        if found is None:
            found = known_bent[key] = _bent(i, there)
        return found

    def _bent(i: int, there: int) -> int:
        reached = set().union(*(found for j, found in unit_ways[i].items() if there >> j & 1))
        shut = any((axis, -sign) in found for axis, sign in reached for j, found in walls[i].items() if there >> j & 1)
        return (max(len(reached) - 1, 0) + shut) * (1 if aside[i] else len(units[i]))

    around = [near[i] | sum(1 << j for j in range(count) if any(near[k] >> j & 1 for k in beside[i]))
              for i in range(count)]
    known_blocks: list[dict[int, int]] = [{} for _ in range(count)]

    def blocks(i: int, there: int) -> int:
        """What unit i costs by making boards not there yet impossible to push straight in."""
        key = there & around[i]
        found = known_blocks[i].get(key)
        if found is None:
            now = there | 1 << i
            found = known_blocks[i][key] = TIGHT * sum(bent(j, now) - bent(j, there) for j in beside[i]
                                                       if not there >> j & 1)
        return found

    earlier_of = [sum(1 << j for j in earlier[i]) for i in range(count)]
    known_ahead: dict[tuple[int, int], int] = {}

    def ahead_of(i: int, now: int) -> int:
        """The boards of earlier stages not there yet when unit i goes in, for each of its boards."""
        left = earlier_of[i] & ~now
        found = known_ahead.get((i, left))
        if found is None:
            found = known_ahead[i, left] = sum(len(units[j]) for j in earlier[i] if left >> j & 1) * len(units[i])
        return found

    known_stages: dict[int, frozenset[str]] = {}

    def stages_left(there: int) -> frozenset[str]:
        found = known_stages.get(there)
        if found is None:
            found = known_stages[there] = frozenset(stage_of[i] for i in range(count) if not there >> i & 1)
        return found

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
                if not there and len(units[i]) > 1 and not aside[i]:    # boards apart: nothing to start with
                    worse += UNSUPPORTED
                if not there and start and not now & start:
                    worse += OTHER_START
                if unit_needs[i] & ~there:
                    worse += TOO_EARLY
                # A board not there yet that this one makes impossible to push straight in: counted at once.
                worse += blocks(i, there)
                if below is not None and worse >= below:
                    continue
                found = (worse, steps + (stage_of[i] != last), astray + ahead_of(i, now), (*done, i), now)
                key = (now, stage_of[i])
                if key not in best or found < best[key]:
                    best[key] = found
        if not best:
            return None
        # Compared by the fewest steps they can still end with: every stage left takes one.
        beam = sorted(best.values(), key=lambda s: (s[0], s[1] + len(stages_left(s[4]) - {stage_of[s[3][-1]]}),
                                                    s[2:]))[:width]
    top = min(beam)
    return top[:3], [(units[i], aside[i]) for i in top[3]]


__all__ = ["Placing", "joint_boards", "mounting_order", "towards"]
