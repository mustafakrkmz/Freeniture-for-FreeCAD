"""The split tree under the gaps between the shelves (November 2026). Pure Python.

The cabinet's grid stays as it is: full-height partitions make the bays, the shelves of a bay make its gaps. Any gap can
be split further, and any space a split makes again, as deep as wanted: a **vertical** split (``x``) stands
*intermediate uprights* in it, a **horizontal** one (``z``) lays *intermediate shelves* in it. One line per split::

    B1G2 x = 300        bay 1, gap 2: one upright; the left space takes the rest, the right one 300 mm clear
    B1G2.1 z = =        the left space of that gap: one shelf in its middle
    B1G2.1.2 x = =      the space above that shelf: one more upright in its middle

* A grid gap is ``B<bay>G<gap>`` (both from 1, the gap from the bottom); the spaces a split makes are its children
  ``.1``, ``.2`` … from the left (``x``) or from the bottom (``z``).
* The sizes are a shelf layout (``shelf_layout``): ``=`` an equal share, ``300`` exactly 300 mm, ``600/3`` split into
  three; the boards between the children are ``PanelThickness`` thick.
* A board is named by its space and its number from the left or the bottom: the uprights of ``B1G2`` are
  ``upright_b1g2_1`` …, the shelves of ``B1G2.1`` are ``ishelf_b1g2_1_1`` …

Every space is split at most once; a line for a space whose parent is not split that way, or a child number past the
split's count, is refused with its reason. ``rekey`` and ``without`` keep the lines right when the grid's gaps change
or spaces are merged (the editor's work).
"""
from dataclasses import dataclass
from functools import lru_cache
import re

from mobilya.i18n import tr

from . import shelf_layout

AXES = ("x", "z")
MAX_DEPTH = 8                   # splits below a grid gap, one inside the other
MAX_BOARDS = 60                 # intermediate boards in one cabinet
_SPACE = re.compile(r"B(\d+)G(\d+)((?:\.\d+)*)", re.IGNORECASE)
_LINE = re.compile(r"\s*(B\d+G\d+(?:\.\d+)*)\s+([xzXZ])\s+(.+?)\s*", re.IGNORECASE)
UPRIGHT_ROLE = re.compile(r"upright_b(\d+)g(\d+)((?:_\d+)*)_(\d+)")
ISHELF_ROLE = re.compile(r"ishelf_b(\d+)g(\d+)((?:_\d+)*)_(\d+)")
# Stage 4: a door over spaces of a split ("B1G2.1", the spaces 2 to 3 of B1G2.1: "B1G2.1.2-3", two leaves: "… pair")
# and a drawer in a space that is not split ("B1G2.1.2"). Their roles: door_s_b1g2_1_2to3 (the right leaf of a pair
# …_r), drawer_s_b1g2_1_2 (its parts drawer_s_b1g2_1_2_face, _side_l …).
_FRONT = re.compile(r"\s*(B\d+G\d+(?:\.\d+)+)(?:\s*-\s*(\d+))?(?:\s+(pair|single))?\s*", re.IGNORECASE)
SPACE_DOOR_ROLE = re.compile(r"door_s_b(\d+)g(\d+)((?:_\d+)+)(?:to(\d+))?(_r)?")
SPACE_DRAWER_ROLE = re.compile(r"drawer_s_b(\d+)g(\d+)((?:_\d+)+)(?:_(face|side_l|side_r|front|back|bottom))?")


@dataclass(frozen=True)
class Split:
    space: str                  # "B1G2.1"
    axis: str                   # "x": uprights side by side | "z": shelves one above the other
    layout: str                 # the children's clear sizes (a shelf layout, normalised)

    @property
    def count(self) -> int:
        """How many spaces it makes."""
        return shelf_layout.shelf_count(self.layout) + 1

    @property
    def boards(self) -> int:
        return self.count - 1

    def children(self) -> list[str]:
        return [f"{self.space}.{k}" for k in range(1, self.count + 1)]

    def text(self) -> str:
        return f"{self.space} {self.axis} {self.layout}"

    def role(self, number: int) -> str:
        """The board ``number`` (from 1, from the left or the bottom)."""
        return f"{'upright' if self.axis == 'x' else 'ishelf'}_{slug(self.space)}_{number}"


def _error(line: str) -> ValueError:
    return ValueError(tr("A split is written like 'B1G2 x = 300': the space (bay 1, gap 2; B1G2.1 is the first space "
                         "a split of it makes), x for uprights side by side or z for shelves one above the other, then "
                         "the sizes from the left or the bottom (= an equal share, 300 mm, 600/2). Not: {line}",
                         line=line))


def space_parts(space: str) -> tuple[int, int, tuple[int, ...]]:
    """(bay 0-based, gap 1-based, the path below the gap) of a space name."""
    match = _SPACE.fullmatch(space.strip())
    if not match:
        raise ValueError(tr("{space} is not a space: write B<bay>G<gap>, e.g. B1G2 or B1G2.1.", space=space))
    path = tuple(int(n) for n in match.group(3).split(".") if n)
    if int(match.group(1)) < 1 or int(match.group(2)) < 1 or any(n < 1 for n in path):
        raise ValueError(tr("{space} is not a space: the bay, the gap and the numbers below count from 1.",
                            space=space))
    return int(match.group(1)) - 1, int(match.group(2)), path


def space_name(bay: int, gap: int, path: tuple[int, ...] = ()) -> str:
    """``space_parts`` back: "B1G2.1"."""
    return f"B{bay + 1}G{gap}" + "".join(f".{n}" for n in path)


def base(space: str) -> str:
    """The grid gap a space lies in: "B1G2.1.2" -> "B1G2"."""
    bay, gap, _ = space_parts(space)
    return space_name(bay, gap)


def parent(space: str) -> str | None:
    """The space a space was split from; None for a grid gap."""
    bay, gap, path = space_parts(space)
    return space_name(bay, gap, path[:-1]) if path else None


def depth(space: str) -> int:
    return len(space_parts(space)[2])


def slug(space: str) -> str:
    """"B1G2.1" -> "b1g2_1" (a role's middle)."""
    bay, gap, path = space_parts(space)
    return f"b{bay + 1}g{gap}" + "".join(f"_{n}" for n in path)


def board_of(role: str) -> tuple[str, str, int] | None:
    """(axis, space, number) of an intermediate board's role; None for any other role."""
    for axis, pattern in (("x", UPRIGHT_ROLE), ("z", ISHELF_ROLE)):
        match = pattern.fullmatch(role)
        if match:
            path = tuple(int(n) for n in match.group(3).split("_") if n)
            return axis, space_name(int(match.group(1)) - 1, int(match.group(2)), path), int(match.group(4))
    return None


def is_board(role: str) -> bool:
    return board_of(role) is not None


def parse_line(line: str) -> Split:
    match = _LINE.fullmatch(str(line))
    if not match:
        raise _error(str(line).strip())
    space = space_name(*space_parts(match.group(1)))
    try:
        layout = shelf_layout.normalise(match.group(3))
    except ValueError:
        raise _error(str(line).strip()) from None
    split = Split(space, match.group(2).lower(), layout)
    if split.count < 2:
        raise ValueError(tr("{space}: a split makes at least two spaces (one board).", space=space))
    return split


def _order(split: Split) -> tuple:
    bay, gap, path = space_parts(split.space)
    return bay, gap, len(path), path


def parse(value: object) -> tuple[str, ...]:
    """``"B1G2 x = =; B1G2.1 z = ="``, a list of lines or () -> the lines, normalised, parents before children."""
    if value is None or value == "":
        return ()
    if isinstance(value, str):
        items = re.split(r"[;\n]", value)
    elif isinstance(value, (list, tuple)):
        items = [str(item) for item in value]
    else:
        raise _error(str(value))
    found = [parse_line(item) for item in items if str(item).strip()]
    return tuple(split.text() for split in sorted(found, key=_order))


def splits(lines: tuple[str, ...]) -> dict[str, Split]:
    """{space: its split} of normalised lines."""
    return dict(_splits(tuple(lines)))


@lru_cache(maxsize=512)
def _splits(lines: tuple[str, ...]) -> dict[str, Split]:
    # read often while a cabinet is built and drilled: parsed once per set of lines (a copy goes out)
    return {split.space: split for split in (parse_line(line) for line in lines)}


def check(lines: tuple[str, ...], gaps: set[str] | None = None) -> None:
    """Every split's space is there: a grid gap (one of ``gaps`` when given) or a child of a split space; no space
    split twice; not deeper than MAX_DEPTH; not more than MAX_BOARDS boards."""
    seen: dict[str, Split] = {}
    for line in lines:
        split = parse_line(line)
        if split.space in seen:
            raise ValueError(tr("{space} is split twice; one split per space (split its spaces again instead).",
                                space=split.space))
        above = parent(split.space)
        if above is None:
            if gaps is not None and split.space not in gaps:
                raise ValueError(tr("{space}: the cabinet has no such gap between its shelves.", space=split.space))
        elif above not in seen:
            raise ValueError(tr("{space}: its space {parent} is not split; split {parent} first.",
                                space=split.space, parent=above))
        elif space_parts(split.space)[2][-1] > seen[above].count:
            raise ValueError(tr("{space}: {parent} makes only {count} spaces.", space=split.space, parent=above,
                                count=seen[above].count))
        if depth(split.space) >= MAX_DEPTH:
            raise ValueError(tr("{space}: at most {count} splits one inside the other.", space=split.space,
                                count=MAX_DEPTH))
        seen[split.space] = split
    if sum(split.boards for split in seen.values()) > MAX_BOARDS:
        raise ValueError(tr("At most {count} intermediate uprights and shelves in one cabinet.", count=MAX_BOARDS))


def leaves(gaps: list[str], lines: tuple[str, ...]) -> list[str]:
    """The spaces that are not split, gap by gap, each in tree order (left/bottom first)."""
    table = splits(lines)

    def walk(space: str) -> list[str]:
        split = table.get(space)
        return [space] if split is None else [leaf for child in split.children() for leaf in walk(child)]

    return [leaf for gap in gaps for leaf in walk(gap)]


def below(space: str, lines: tuple[str, ...]) -> tuple[str, ...]:
    """The lines splitting ``space`` and everything inside it."""
    return tuple(line for line in lines if _inside(parse_line(line).space, space))


def _inside(space: str, outer: str) -> bool:
    return space == outer or space.upper().startswith(outer.upper() + ".")


def without(lines: tuple[str, ...], space: str) -> tuple[str, ...]:
    """The lines with ``space``'s split and everything inside it taken out (its spaces merged back into one)."""
    return tuple(line for line in lines if not _inside(parse_line(line).space, space))


def rekey(lines: tuple[str, ...], bay: int, moves: dict[int, int | None]) -> tuple[str, ...]:
    """The lines after the gaps of ``bay`` (0-based) were renumbered: ``moves`` maps an old gap number to its new one,
    or None when that gap is gone (its splits go with it). Gaps of other bays and gaps not in ``moves`` stay."""
    result = []
    for line in lines:
        split = parse_line(line)
        b, gap, path = space_parts(split.space)
        if b != bay or gap not in moves:
            result.append(line)
        elif moves[gap] is not None:
            result.append(Split(space_name(b, moves[gap], path), split.axis, split.layout).text())
    return parse(result)


def child_bounds(split: Split, low: str, high: str, thickness: str = "PanelThickness") -> list[tuple[str, str]]:
    """(low, high) expressions of each child along the split's axis, between ``low`` and ``high`` (the faces of the
    space), boards ``thickness`` thick between them."""
    sizes = shelf_layout.gap_expressions(split.layout, low, high, thickness)
    result = []
    start = low
    for k, size in enumerate(sizes):
        end = f"({start} + {size})"
        result.append((start, end))
        start = f"({end} + {thickness})"
    return result


def child_sizes(split: Split, room: float, thickness: float) -> list[float]:
    """The children's clear sizes in mm in a space ``room`` mm across (along the split's axis)."""
    return shelf_layout.gap_sizes(split.layout, room, thickness)


@dataclass(frozen=True)
class Front:
    """A door over one space of a split or over spaces side by side of one split (``last``: the number of the last
    one, 0 for one space), one leaf or a pair; or a drawer in a space (``last`` 0, never a pair)."""
    space: str                  # the first (or only) space: "B1G2.1.2"
    last: int = 0
    pair: bool = False

    def spaces(self) -> list[str]:
        """The spaces it covers, from the left or the bottom."""
        if not self.last:
            return [self.space]
        above, first = parent(self.space), space_parts(self.space)[2][-1]
        return [f"{above}.{n}" for n in range(first, self.last + 1)]

    def text(self) -> str:
        return self.space + (f"-{self.last}" if self.last else "") + (" pair" if self.pair else "")

    @property
    def slug(self) -> str:
        return slug(self.space) + (f"to{self.last}" if self.last else "")

    def door_role(self, right: bool = False) -> str:
        return f"door_s_{self.slug}" + ("_r" if right else "")

    def drawer_role(self) -> str:
        return f"drawer_s_{slug(self.space)}"


def _front_error(text: str) -> ValueError:
    return ValueError(tr("A door or a drawer in a space is written like 'B1G2.1' (bay 1, gap 2, its first space), "
                         "'B1G2.1.2-3' (the spaces 2 to 3 of B1G2.1: one door over them) or 'B1G2.1 pair' (two "
                         "doors). Not: {value}", value=text))


def parse_front(text: str) -> Front:
    match = _FRONT.fullmatch(str(text))
    if not match:
        raise _front_error(str(text).strip())
    space = space_name(*space_parts(match.group(1)))
    last = int(match.group(2)) if match.group(2) else 0
    first = space_parts(space)[2][-1]
    if last and last < first:
        raise _front_error(str(text).strip())
    return Front(space, 0 if last == first else last, (match.group(3) or "").lower() == "pair")


def parse_fronts(value: object, drawers: bool = False) -> tuple[str, ...]:
    """``"B1G2.1; B1G2.2-3 pair"``, a list or () -> the texts, normalised and sorted; a drawer takes one space."""
    if value is None or value == "":
        return ()
    if isinstance(value, str):
        items = re.split(r"[;\n]", value)
    elif isinstance(value, (list, tuple)):
        items = [str(item) for item in value]
    else:
        raise _front_error(str(value))
    found = []
    for item in items:
        if not str(item).strip():
            continue
        front = parse_front(item)
        if drawers and (front.last or front.pair):
            raise ValueError(tr("A drawer goes into one space: {value}", value=str(item).strip()))
        found.append(front)
    keyed = sorted({f.text(): f for f in found}.values(), key=lambda f: (_order(Split(f.space, "x", "= =")), f.last))
    return tuple(f.text() for f in keyed)


def front_of_role(role: str) -> tuple[str, str] | None:
    """("door", its front text without pair) or ("drawer", its space) of a space door's or drawer's role (a door's
    right leaf too); None for any other role."""
    match = SPACE_DOOR_ROLE.fullmatch(role)
    if match:
        path = tuple(int(n) for n in match.group(3).split("_") if n)
        space = space_name(int(match.group(1)) - 1, int(match.group(2)), path)
        return "door", space + (f"-{match.group(4)}" if match.group(4) else "")
    match = SPACE_DRAWER_ROLE.fullmatch(role)
    if match:
        path = tuple(int(n) for n in match.group(3).split("_") if n)
        return "drawer", space_name(int(match.group(1)) - 1, int(match.group(2)), path)
    return None


def label(space: str) -> str:
    """"bay 1, gap 2" or "bay 1, gap 2 · 1.2" for a message or a part's name."""
    bay, gap, path = space_parts(space)
    words = tr("bay {bay}, gap {gap}", bay=bay + 1, gap=gap)
    return words + (" · " + ".".join(str(n) for n in path) if path else "")


__all__ = ["AXES", "Front", "ISHELF_ROLE", "SPACE_DOOR_ROLE", "SPACE_DRAWER_ROLE", "front_of_role", "parse_front",
           "parse_fronts", "MAX_BOARDS", "MAX_DEPTH", "UPRIGHT_ROLE", "Split", "base", "below", "board_of",
           "check", "child_bounds", "child_sizes", "depth", "is_board", "label", "leaves", "parent", "parse",
           "parse_line", "rekey", "slug", "space_name", "space_parts", "splits", "without"]
