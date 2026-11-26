"""The shelves-and-uprights window's work (November 2026, interior layout stage 3). Pure Python.

The window shows the cabinet from the front, every space that is not split a box to click. What it does to the
cabinet is here, each a function from a cabinet to a ``Change``:

* ``split``: a space split **horizontally** (``z``: shelves) or **vertically** (``x``: uprights) into ``count`` equal
  spaces. A gap between the shelves of a bay split horizontally gets real shelves of the bay (its layout keeps the
  other gaps as they are: the gap becomes ``=/n`` or ``<mm>/n``); every other split is a line of ``Cabinet.splits``.
  An upright needs fixed boards under and over it: the change asks "… must be fixed. Make it so?" and, confirmed,
  puts those shelves into ``Cabinet.fixed_shelves`` (fixed for good).
* ``merge``: spaces side by side (of one split, or gaps of one bay) become one: the boards between them go, and so
  does everything inside them (asked first when there is something).
* ``set_sizes``: the sizes of the spaces a split (or a bay's shelves) makes, as a layout text with the same number of
  spaces.

A shelf put in or taken out renumbers the gaps above it: the splits, the shelves kept fixed, the part exceptions,
the door map, the gap drawers and fittings follow their gap (``_renamed``); a door that no longer fits is left out
with its reason (``door_map.fit``). The bays themselves (full-height partitions) stay the form's.

Stage 4, the doors and drawers tab: ``add_door`` puts one door over the chosen spaces (whole gaps: a door of the door
map, ``Cabinet.gap_doors``; spaces of one split side by side: ``Cabinet.space_doors``) or one on each; ``remove_door``,
``pair_door`` (two leaves or one), ``add_drawer`` and ``remove_drawer`` (a gap drawer or a drawer in a space,
``Cabinet.space_drawers``). The doors and drawers follow their spaces when spaces are renamed; a merge takes out the
ones inside (a door over exactly the merged spaces stays over the one space they become).
"""
from dataclasses import dataclass, replace
import re

from mobilya.domain import interior_tree as tree
from mobilya.domain import shelf_layout
from mobilya.domain.cabinet import GAP_CODE, GAP_DOOR_PAIR, Cabinet, gap_door_span
from mobilya.i18n import tr

AXES = ("x", "z")
_ROLE_NUMBER = re.compile(r"(door|drawer)_(?:b(\d)_)?(\d+)(.*)")


@dataclass(frozen=True)
class Space:
    name: str                                   # "B1G2" (a gap of the bay) or "B1G2.1" (a space of a split)
    box: tuple[float, float, float, float]      # x0, x1, z0, z1 (cabinet mm, clear)
    grid: bool                                  # a gap between the shelves of the bay

    @property
    def width(self) -> float:
        return self.box[1] - self.box[0]

    @property
    def height(self) -> float:
        return self.box[3] - self.box[2]


@dataclass(frozen=True)
class Change:
    cabinet: Cabinet | None = None              # the cabinet after it; None when refused or asked
    question: str = ""                          # ask first; call again with confirm=True on yes
    message: str = ""                           # why it is refused, or what else happened (doors left out)


def spaces(cabinet: Cabinet) -> list[Space]:
    """Every space that is not split, gap by gap (bays from the left, gaps from the bottom), each in tree order."""
    table = tree.splits(cabinet.splits)
    boxes = cabinet.space_boxes()
    result = []
    for bay, gap, x0, x1, z0, z1 in cabinet.gaps():
        name = tree.space_name(bay, gap)
        if name not in table:
            result.append(Space(name, (x0, x1, z0, z1), True))
            continue
        for leaf in tree.leaves([name], cabinet.splits):
            result.append(Space(leaf, boxes[leaf], False))
    return result


def parent_of(cabinet: Cabinet, name: str) -> str:
    """What the sizes of a space belong to: the split that made it ("B1G2.1" -> "B1G2"), or its bay ("B1")."""
    above = tree.parent(name)
    return above if above is not None else f"B{tree.space_parts(name)[0] + 1}"


def sizes_text(cabinet: Cabinet, owner: str) -> str:
    """The layout of a split ("B1G2") or of a bay's shelves ("B1")."""
    if re.fullmatch(r"B\d+", owner):
        return cabinet.bay_layout(int(owner[1:]) - 1)
    return tree.splits(cabinet.splits)[owner].layout


# ------------------------------------------------------------------------------------------- splitting
def split(cabinet: Cabinet, names: list[str], axis: str, count: int = 2, confirm: bool = False) -> Change:
    """Split each space of ``names`` into ``count`` equal spaces: shelves (``z``) or uprights (``x``)."""
    if axis not in AXES or not 2 <= int(count) <= shelf_layout.MAX_PARTS:
        return Change(message=tr("A space is split into 2 to {count} spaces.", count=shelf_layout.MAX_PARTS))
    leaves = {space.name: space for space in spaces(cabinet)}
    if not names or any(name not in leaves for name in names):
        return Change(message=tr("Choose one or more spaces first."))
    if axis == "x":
        needed = sorted({role for name in names for role in cabinet.space_boards(name)
                         if role and not cabinet.shelf_fixed(role)})
        if needed and not confirm:
            shelves = ", ".join(cabinet.shelf_name(role) for role in needed)
            return Change(question=tr("For this upright {shelves} must be fixed. Make it so? (It then stays fixed.)",
                                      shelves=shelves))
        if needed:
            cabinet = replace(cabinet, fixed_shelves=tuple(cabinet.fixed_shelves) + tuple(needed))
    # From the top and the right, so a shelf put into a gap never renames a gap still to be split.
    said = []
    for name in sorted(names, key=lambda n: tree.space_parts(n), reverse=True):
        if axis == "z" and leaves[name].grid:
            bay, gap, _ = tree.space_parts(name)
            values = _bay_split(cabinet, bay, gap, int(count))
        else:
            line = f"{name} {axis} {' '.join(['='] * int(count))}"
            values = {"splits": tuple(cabinet.splits) + (line,)}
        result = _built(cabinet, values)
        if result.cabinet is None:
            return result
        cabinet = result.cabinet
        said += [result.message] if result.message else []
    return Change(cabinet, message="\n".join(said))


def _tokens(cabinet: Cabinet, bay: int) -> list[str]:
    """One token per gap of a bay, from the bottom, that keeps every gap as it is: "=" for an equal share of its own,
    the size in mm for the rest."""
    found = shelf_layout.tokens(cabinet.bay_layout(bay))
    sizes = cabinet.bay_gap_sizes(bay)
    result = []
    for token in found:
        if token.fill and token.parts == 1:
            result.append("=")
        else:
            result += [_mm(sizes[len(result) + k]) for k in range(token.parts)]
    return result


def _mm(value: float) -> str:
    return f"{round(value, 2):g}"


def _layout(tokens: list[str]) -> str:
    """The tokens as a layout that keeps them: the top gap takes the rest when no gap is an equal share."""
    if not any(t.startswith("=") for t in tokens):
        tokens = tokens[:-1] + ["="]
    return shelf_layout.normalise(" ".join(tokens))


def _layouts(cabinet: Cabinet, bay: int, text: str) -> tuple[str, ...]:
    return tuple(text if b == bay else cabinet.bay_layout(b) for b in range(cabinet.bay_count))


def _bay_split(cabinet: Cabinet, bay: int, gap: int, count: int) -> dict:
    tokens = _tokens(cabinet, bay)
    own = tokens[gap - 1]
    tokens[gap - 1] = f"{own}/{count}"
    extra = count - 1

    def gaps(old: int, low: bool = True) -> int:
        return old if old < gap or (old == gap and low) else old + extra

    shelves = {k: k if k < gap else k + extra for k in range(1, len(tokens))}
    values = {"shelf_layouts": _layouts(cabinet, bay, _layout(tokens))}
    values.update(_renamed(cabinet, bay, gaps, shelves, {tree.space_name(bay, g): tree.space_name(bay, gaps(g))
                                                        for g in range(gap + 1, len(tokens) + 1)}))
    return values


# ------------------------------------------------------------------------------------------- merging
def merge(cabinet: Cabinet, names: list[str], confirm: bool = False) -> Change:
    """The spaces side by side that hold ``names`` become one; the boards between them and everything inside go."""
    if len(names) < 2:
        return Change(message=tr("Choose two or more spaces side by side to merge."))
    owner, children = _siblings(names)
    if owner is None:
        return Change(message=tr("These spaces are in different bays; a full-height partition is changed in the "
                                 "form (number of partitions)."))
    numbers = sorted(children)
    if numbers != list(range(numbers[0], numbers[-1] + 1)):
        return Change(message=tr("The spaces to merge must be side by side (or one above the other) with nothing "
                                 "between them."))
    low, high = numbers[0], numbers[-1]
    if re.fullmatch(r"B\d+", owner):
        bay = int(owner[1:]) - 1
        inside = [tree.space_name(bay, g) for g in range(low, high + 1)]
    else:
        inside = [f"{owner}.{n}" for n in range(low, high + 1)]
    gone = [line for name in inside for line in tree.below(name, cabinet.splits)]
    boards = sum(tree.parse_line(line).boards for line in gone)
    doors, drawers, fronts = _merged_fronts(cabinet, inside)
    if (boards or fronts) and not confirm:
        if not fronts:
            return Change(question=tr("There are {count} boards inside these spaces (intermediate uprights or "
                                      "shelves); they go too. Merge?", count=boards))
        return Change(question=tr("There are {boards} boards and {fronts} doors or drawers inside these spaces; they "
                                  "go too. Merge?", boards=boards, fronts=fronts))
    kept = tuple(line for line in cabinet.splits if line not in gone)
    cabinet = replace(cabinet, splits=kept, fixed_shelves=tuple(
        r for r in cabinet.fixed_shelves if not _inside_any(r, inside)), space_doors=doors, space_drawers=drawers,
        overrides=_front_overrides(cabinet.overrides, doors, drawers))
    if re.fullmatch(r"B\d+", owner):
        return _built(cabinet, _bay_merge(cabinet, bay, low, high))
    return _built(cabinet, _split_merge(cabinet, owner, low, high))


def _within(space: str, outer: str) -> bool:
    return space == outer or space.startswith(outer + ".")


def _merged_fronts(cabinet: Cabinet, inside: list[str]) -> tuple[tuple, tuple, int]:
    """(the space doors, the space drawers, how many go) when the spaces ``inside`` become one: what lies inside them
    goes, a door over exactly them stays over the one space they become."""
    doors, gone = [], 0
    for text in cabinet.space_doors:
        front = tree.parse_front(text)
        covered = front.spaces()
        if covered == inside:
            doors.append(tree.Front(inside[0], 0, front.pair).text())
        elif any(_within(s, i) for s in covered for i in inside):
            gone += 1
        else:
            doors.append(text)
    drawers = [s for s in cabinet.space_drawers if not any(_within(s, i) for i in inside)]
    gone += len(cabinet.space_drawers) - len(drawers)
    return tuple(doors), tuple(drawers), gone


def _line(override) -> str:
    """An exception as its native line ``role/key=value`` (an ``Override`` or the line itself)."""
    return override.text() if hasattr(override, "text") else str(override)


def _front_overrides(overrides: tuple, doors, drawers) -> tuple:
    """The exceptions without those of space doors and drawers that are gone or now cover other spaces."""
    roles = set()
    for text in doors:
        front = tree.parse_front(text)
        roles |= {front.door_role(), front.door_role(True)} if front.pair else {front.door_role()}
    roles |= {tree.Front(space).drawer_role() for space in drawers}
    kept = []
    for line in overrides:
        head = _line(line).partition("/")[0]
        owner = _front_owner(head)
        if owner is None or owner[0] in roles:
            kept.append(line)
    return tuple(kept)


def _front_owner(role: str) -> tuple[str, str] | None:
    """(the door's or drawer's role, the rest: a frame part's or a box part's suffix) of a space front's part."""
    for split_at in range(len(role), 0, -1):
        head, rest = role[:split_at], role[split_at:]
        if (rest == "" or rest.startswith("_")) and tree.front_of_role(head) is not None and \
                not head.endswith(("_face", "_side_l", "_side_r", "_front", "_back", "_bottom")):
            return head, rest
    return None


def _inside_any(role: str, spaces_: list[str]) -> bool:
    board = tree.board_of(role)
    return board is not None and any(board[1] == s or board[1].startswith(s + ".") for s in spaces_)


def _siblings(names: list[str]) -> tuple[str | None, set[int]]:
    """(the split or bay "B<n>" whose spaces hold all ``names``, the numbers of those spaces)."""
    paths = []
    for name in names:
        bay, gap, path = tree.space_parts(name)
        paths.append((bay, (gap, *path)))
    if len({bay for bay, _ in paths}) != 1:
        return None, set()
    bay = paths[0][0]
    common = 0
    while all(len(p) > common + 1 for _, p in paths) and len({p[common] for _, p in paths}) == 1:
        common += 1
    numbers = {p[common] for _, p in paths}
    if common == 0:
        return f"B{bay + 1}", numbers
    first = paths[0][1]
    return tree.space_name(bay, first[0], tuple(first[1:common])), numbers


def _bay_merge(cabinet: Cabinet, bay: int, low: int, high: int) -> dict:
    tokens = _tokens(cabinet, bay)
    sizes = cabinet.bay_gap_sizes(bay)
    merged = sum(sizes[low - 1:high]) + (high - low) * cabinet.panel_thickness
    tokens = tokens[:low - 1] + [_mm(merged)] + tokens[high:]
    extra = high - low

    def gaps(old: int, _low: bool = True) -> int:
        return old if old <= low else (low if old <= high else old - extra)

    shelves = {k: (k if k < low else (None if k < high else k - extra)) for k in range(1, len(sizes))}
    values = {"shelf_layouts": _layouts(cabinet, bay, _layout(tokens))}
    values.update(_renamed(cabinet, bay, gaps, shelves, {tree.space_name(bay, g): tree.space_name(bay, gaps(g))
                                                        for g in range(high + 1, len(sizes) + 1)}))
    return values


def _split_merge(cabinet: Cabinet, owner: str, low: int, high: int) -> dict:
    table = tree.splits(cabinet.splits)
    split_ = table[owner]
    room = cabinet.space_room(owner)[0 if split_.axis == "x" else 1]
    sizes = tree.child_sizes(split_, room, cabinet.panel_thickness)
    tokens = _child_tokens(split_, sizes)
    merged = sum(sizes[low - 1:high]) + (high - low) * cabinet.panel_thickness
    tokens = tokens[:low - 1] + [_mm(merged)] + tokens[high:]
    extra = high - low
    lines = [line for line in cabinet.splits if tree.parse_line(line).space != owner]
    if len(tokens) > 1:
        lines.append(f"{owner} {split_.axis} {_layout(tokens)}")
    renames = {f"{owner}.{n}": f"{owner}.{n - extra}" for n in range(high + 1, split_.count + 1)}
    boards = {n: (n if n < low else (None if n < high else n - extra)) for n in range(1, split_.count)}
    return _renamed(cabinet, -1, None, {}, renames, (owner, split_.axis, boards), tuple(lines))


def _child_tokens(split_: tree.Split, sizes: list[float]) -> list[str]:
    result = []
    for token in shelf_layout.tokens(split_.layout):
        if token.fill and token.parts == 1:
            result.append("=")
        else:
            result += [_mm(sizes[len(result) + k]) for k in range(token.parts)]
    return result


# ------------------------------------------------------------------------------------------- sizes
def set_sizes(cabinet: Cabinet, owner: str, text: str) -> Change:
    """The sizes of the spaces of a split ("B1G2.1") or the gaps of a bay ("B1"): the same number of spaces."""
    try:
        layout = shelf_layout.normalise(text)
    except ValueError as exc:
        return Change(message=str(exc))
    count = shelf_layout.shelf_count(layout)
    if re.fullmatch(r"B\d+", owner):
        bay = int(owner[1:]) - 1
        if count != cabinet.bay_shelf_count(bay):
            return Change(message=tr("The sizes keep the number of spaces ({count}); split or merge to change it.",
                                     count=cabinet.bay_shelf_count(bay) + 1))
        return _built(cabinet, {"shelf_layouts": _layouts(cabinet, bay, layout)})
    split_ = tree.splits(cabinet.splits).get(owner)
    if split_ is None:
        return Change(message=tr("Choose a space first."))
    if count + 1 != split_.count:
        return Change(message=tr("The sizes keep the number of spaces ({count}); split or merge to change it.",
                                 count=split_.count))
    lines = tuple(f"{owner} {split_.axis} {layout}" if tree.parse_line(line).space == owner else line
                  for line in cabinet.splits)
    return _built(cabinet, {"splits": lines})


# ------------------------------------------------------------------------------------------- renaming
def _renamed(cabinet: Cabinet, bay: int, gaps, shelves: dict, spaces_: dict, boards: tuple | None = None,
             lines: tuple | None = None) -> dict:
    """The fields that name gaps, shelves or spaces, after the gaps of ``bay`` were renumbered (``gaps(old, low)``:
    the new number of a gap, the lowest or the highest of what it became) and its shelves (``shelves``: old number ->
    new or None), the spaces renamed (``spaces_``: old name -> new), and the boards of one split renumbered
    (``boards``: (its space, axis, {old: new or None})); ``lines``: the splits to rename instead of the cabinet's."""
    def space(name: str) -> str:
        for old in sorted(spaces_, key=len, reverse=True):
            if name == old or name.startswith(old + "."):
                return spaces_[old] + name[len(old):]
        return name

    def front(text: str) -> str:
        item = tree.parse_front(text)
        last = 0
        if item.last:
            last = tree.space_parts(space(f"{tree.parent(item.space)}.{item.last}"))[2][-1]
        return tree.Front(space(item.space), last, item.pair).text()

    def role(old: str) -> str | None:
        owner = _front_owner(old)
        if owner is not None:
            kind, text = tree.front_of_role(owner[0])
            right = owner[0].endswith("_r") and kind == "door"
            item = tree.parse_front(front(text))
            return (item.door_role(right) if kind == "door" else item.drawer_role()) + owner[1]
        board = tree.board_of(old)
        if board is not None:
            axis, where, number = board
            if boards is not None and where == boards[0] and axis == boards[1]:
                number = boards[2].get(number, number)
                if number is None:
                    return None
            return tree.Split(space(where), axis, "= =").role(number)
        match = re.fullmatch(r"shelf_(?:b(\d)_)?(\d+)", old)
        if match and gaps is not None and int(match.group(1) or 1) - 1 == bay and \
                (match.group(1) or not cabinet.partition_count):
            number = shelves.get(int(match.group(2)), int(match.group(2)))
            return None if number is None else cabinet.shelf_identity(bay, number)[1]
        match = _ROLE_NUMBER.fullmatch(old)
        if match and gaps is not None and int(match.group(2) or 1) - 1 == bay and int(match.group(3)) > 10:
            number = int(match.group(3))
            pair = 40 if number > 50 else 0
            new = gaps(number - 10 - pair) + 10 + pair
            prefix = f"{match.group(1)}_b{bay + 1}_" if match.group(2) else f"{match.group(1)}_"
            return f"{prefix}{new}{match.group(4)}"
        return old

    values: dict = {}
    values["splits"] = tree.parse([f"{space(s.space)} {s.axis} {s.layout}" for s in (
        tree.parse_line(line) for line in (cabinet.splits if lines is None else lines))])
    values["fixed_shelves"] = tuple(sorted({r for r in (role(old) for old in cabinet.fixed_shelves) if r}))
    overrides = []
    for line in cabinet.overrides:
        text = _line(line)
        head, sep, rest = text.partition("/")
        new = role(head)
        if new is not None:
            overrides.append(new + sep + rest)
    values["overrides"] = tuple(overrides)
    values["space_doors"] = tuple(front(text) for text in cabinet.space_doors)
    values["space_drawers"] = tuple(front(text) for text in cabinet.space_drawers)
    if gaps is not None:
        values["gap_doors"] = tuple(_door(code, bay, gaps) for code in cabinet.gap_doors)
        values["gap_drawers"] = tuple(sorted({_code(code, bay, gaps) for code in cabinet.gap_drawers}))
        values["gap_fittings"] = tuple(_fitting(text, bay, gaps) for text in cabinet.gap_fittings)
    return values


def _code(code: int, bay: int, gaps) -> int:
    if code // GAP_CODE - 1 != bay:
        return code
    return (bay + 1) * GAP_CODE + gaps(code % GAP_CODE)


def _fitting(text: str, bay: int, gaps) -> str:
    code, sep, kind = str(text).partition(":")
    return f"{_code(int(code), bay, gaps)}{sep}{kind}" if code.strip().isdigit() else text


def _door(code: int, bay: int, gaps) -> int:
    b0, b1, g0, g1 = gap_door_span(code)
    if not b0 <= bay <= b1 or b0 != b1:
        return code
    return Cabinet.gap_door_code(b0, b1, gaps(g0, True), gaps(g1, False), code >= GAP_DOOR_PAIR)


def _built(cabinet: Cabinet, values: dict) -> Change:
    """The cabinet with ``values``; doors, drawers and fittings that no longer fit are left out with their reason."""
    try:
        return Change(replace(cabinet, **values))
    except ValueError as first:
        from . import door_map
        doors = values.get("gap_doors", cabinet.gap_doors)
        drawers = values.get("gap_drawers", cabinet.gap_drawers)
        fittings = values.get("gap_fittings", cabinet.gap_fittings)
        space_doors = values.get("space_doors", cabinet.space_doors)
        space_drawers = values.get("space_drawers", cabinet.space_drawers)
        try:
            base = replace(cabinet, **{**values, "gap_doors": (), "gap_drawers": (), "gap_fittings": (),
                                       "space_doors": (), "space_drawers": ()})
        except ValueError:
            return Change(message=str(first))
        fitted, dropped = door_map.fit(base, doors, drawers, fittings, space_doors, space_drawers)
        return Change(fitted, message="\n".join(why for _, why in dropped))


# ------------------------------------------------------------------------------------------- doors and drawers
@dataclass(frozen=True)
class FrontBox:
    """A door or a drawer front as the window draws it."""
    kind: str                                   # door | drawer
    role: str
    box: tuple[float, float, float, float]      # x0, x1, z0, z1 (cabinet mm)
    hinge: str = ""                             # a door's hinge side
    spaces: tuple[str, ...] = ()                # the spaces it closes (not split ones)


def fronts(cabinet: Cabinet) -> list[FrontBox]:
    """Every door (as built: the rule's, the door map's, those over spaces) and every drawer front of the shelf zone,
    with the spaces it closes."""
    result = []
    leaves = spaces(cabinet)
    for leaf in cabinet.door_leaves():
        if leaf.track or leaf.axis != "X":
            continue
        x, _, z = leaf.position
        box = (x, x + leaf.size[0], z, z + leaf.size[2])
        result.append(FrontBox("door", leaf.role, box, leaf.hinge_side, tuple(_closed(leaves, box))))
    for _, prefix in cabinet.drawer_boxes():
        face = next((p for p in cabinet.parts() if p.role == f"{prefix}_face"), None)
        if face is None:
            continue
        box = (face.position[0], face.position[0] + face.size[0], face.position[2], face.position[2] + face.size[2])
        result.append(FrontBox("drawer", prefix, box, "", tuple(_closed(leaves, box))))
    return result


def _closed(leaves: list[Space], box: tuple) -> list[str]:
    x0, x1, z0, z1 = box
    return [s.name for s in leaves if s.box[0] < x1 - 1 and s.box[1] > x0 + 1 and s.box[2] < z1 - 1 and
            s.box[3] > z0 + 1]


def _cells(cabinet: Cabinet, names: list[str]) -> list[tuple[int, int]] | None:
    """(bay, gap) of the grid gaps the chosen spaces fill whole; None when a split gap is chosen only in part."""
    leaves = spaces(cabinet)
    chosen = set(names)
    cells = sorted({tree.space_parts(n)[:2] for n in names})
    for bay, gap in cells:
        whole = {s.name for s in leaves if tree.base(s.name) == tree.space_name(bay, gap)}
        if not whole <= chosen:
            return None
    return cells


def _space_front(cabinet: Cabinet, names: list[str]) -> tuple[tree.Front | None, str]:
    """The door over the chosen spaces of one split gap: one space, a split space whole, or spaces side by side of one
    split; (None, why) when they do not make one."""
    bases = {tree.base(n) for n in names}
    if len(bases) != 1:
        return None, tr("One door goes over whole gaps (of bays side by side) or over spaces of one gap.")
    paths = [tree.space_parts(n)[2] for n in names]
    common = 0
    while all(len(p) > common for p in paths) and len({p[common] for p in paths}) == 1:
        common += 1
    bay, gap, _ = tree.space_parts(names[0])
    owner = tree.space_name(bay, gap, paths[0][:common])
    if len(names) == 1 or owner in names:
        return tree.Front(names[0]), ""
    numbers = sorted({p[common] for p in paths})
    split_ = tree.splits(cabinet.splits)[owner]
    children = [f"{owner}.{n}" for n in range(numbers[0], numbers[-1] + 1)]
    wanted = set(tree.leaves(children, cabinet.splits))
    if wanted != set(names):
        missing = sorted(wanted - set(names))
        if missing:
            return None, tr("The chosen spaces do not make a rectangle for one door: choose {spaces} too, or fewer "
                            "spaces.", spaces=", ".join(cabinet.space_label(m) for m in missing))
        return None, tr("The chosen spaces do not make a rectangle for one door.")
    if numbers[0] == 1 and numbers[-1] == split_.count:
        return tree.Front(owner), ""
    return tree.Front(children[0], numbers[-1]), ""


def _doors_on(cabinet: Cabinet, names: list[str]) -> tuple[list[int], list[str]]:
    """(the door map codes, the space door texts) of the doors closing any of the chosen spaces."""
    chosen = set(names)
    cells = {tree.space_parts(n)[:2] for n in names}
    codes = [code for code, span in zip(cabinet.gap_doors, cabinet.gap_door_spans())
             if set(cabinet.gap_door_cells(span) or ()) & cells]
    texts = [text for text in cabinet.space_doors
             if set(tree.leaves(tree.parse_front(text).spaces(), cabinet.splits)) & chosen]
    return codes, texts


def _with_doors(cabinet: Cabinet, codes, texts) -> Change:
    from . import door_map
    codes, texts = tuple(sorted(set(codes))), tuple(texts)
    try:
        kept = _front_overrides(door_map.kept_overrides(cabinet, codes), texts, cabinet.space_drawers)
        return Change(replace(cabinet, gap_doors=codes, space_doors=texts, overrides=kept))
    except ValueError as exc:
        return Change(message=str(exc))


def add_door(cabinet: Cabinet, names: list[str], each: bool = False) -> Change:
    """One door over the chosen spaces (``each``: one on every chosen space without a door). Whole gaps get a door of
    the door map, spaces of a split gap a door over spaces."""
    known = {s.name for s in spaces(cabinet)}
    if not names or any(n not in known for n in names):
        return Change(message=tr("Choose one or more spaces first."))
    codes, texts = _doors_on(cabinet, names)
    from . import door_map
    if each:
        taken = {n for f in fronts(cabinet) if f.kind == "door" for n in f.spaces}
        free = [n for n in names if n not in taken]
        if not free:
            return Change(message=tr("Every chosen space has a door already."))
        new_codes, new_texts = list(cabinet.gap_doors), list(cabinet.space_doors)
        for name in free:
            if tree.depth(name):
                new_texts.append(tree.Front(name).text())
            else:
                bay, gap, _ = tree.space_parts(name)
                new_codes.append(Cabinet.gap_door_code(bay, bay, gap, gap))
        return _with_doors(cabinet, new_codes, tree.parse_fronts(new_texts))
    if codes or texts or any(n in {s for f in fronts(cabinet) if f.kind == "door" for s in f.spaces} for n in names):
        return Change(message=tr("A chosen space has a door already: take it off first."))
    cells = _cells(cabinet, names)
    if cells is not None:
        try:
            new = door_map.add_merged(cabinet, cells)
        except ValueError as exc:
            return Change(message=str(exc))
        return _with_doors(cabinet, new, cabinet.space_doors)
    front, why = _space_front(cabinet, names)
    if front is None:
        return Change(message=why)
    return _with_doors(cabinet, cabinet.gap_doors, tree.parse_fronts(tuple(cabinet.space_doors) + (front.text(),)))


def remove_door(cabinet: Cabinet, names: list[str]) -> Change:
    """The doors closing the chosen spaces off (a door of the door map or a door over spaces)."""
    codes, texts = _doors_on(cabinet, names)
    if not codes and not texts:
        return Change(message=tr("There is no door of the door map or over spaces on the chosen spaces (the bay's "
                                 "doors by their number are set in the form)."))
    return _with_doors(cabinet, [c for c in cabinet.gap_doors if c not in codes],
                       [t for t in cabinet.space_doors if t not in texts])


def pair_door(cabinet: Cabinet, names: list[str], two: bool) -> Change:
    """The door on the chosen spaces made two doors meeting in the middle (``two``) or one door again."""
    codes, texts = _doors_on(cabinet, names)
    if len(codes) + len(texts) != 1:
        return Change(message=tr("Choose the spaces of one door to make it two doors or one."))
    if codes:
        b0, b1, g0, g1 = gap_door_span(codes[0])
        new = Cabinet.gap_door_code(b0, b1, g0, g1, pair=two)
        return _with_doors(cabinet, [new if c == codes[0] else c for c in cabinet.gap_doors], cabinet.space_doors)
    front = tree.parse_front(texts[0])
    new = tree.Front(front.space, front.last, two).text()
    return _with_doors(cabinet, cabinet.gap_doors, [new if t == texts[0] else t for t in cabinet.space_doors])


def add_drawer(cabinet: Cabinet, names: list[str]) -> Change:
    """A drawer in every chosen space without one: a drawer between the shelves in a gap, a drawer in a space of a
    split."""
    known = {s.name for s in spaces(cabinet)}
    if not names or any(n not in known for n in names):
        return Change(message=tr("Choose one or more spaces first."))
    drawers, codes = list(cabinet.space_drawers), list(cabinet.gap_drawers)
    for name in names:
        if tree.depth(name):
            drawers.append(name)
        else:
            bay, gap, _ = tree.space_parts(name)
            codes.append(cabinet.gap_drawer_code(bay, gap))
    try:
        return Change(replace(cabinet, space_drawers=tree.parse_fronts(drawers, drawers=True),
                              gap_drawers=tuple(sorted(set(codes)))))
    except ValueError as exc:
        return Change(message=str(exc))


def remove_drawer(cabinet: Cabinet, names: list[str]) -> Change:
    """The drawers in the chosen spaces out."""
    chosen = set(names)
    drawers = tuple(s for s in cabinet.space_drawers if s not in chosen)
    cells = {tree.space_parts(n)[:2] for n in names if not tree.depth(n)}
    codes = tuple(c for c in cabinet.gap_drawers if (c // GAP_CODE - 1, c % GAP_CODE) not in cells)
    if drawers == cabinet.space_drawers and codes == cabinet.gap_drawers:
        return Change(message=tr("There is no drawer in the chosen spaces (the drawer block is set in the form)."))
    try:
        values = {"space_drawers": drawers, "gap_drawers": codes}
        values["overrides"] = _front_overrides(cabinet.overrides, cabinet.space_doors, drawers)
        return Change(replace(cabinet, **values))
    except ValueError as exc:
        return Change(message=str(exc))


# ------------------------------------------------------------------ November 2026: the door map's tools in the window
def _grid_cells(names: list[str]) -> set[tuple[int, int]]:
    """(bay, gap) of the gaps the chosen spaces are in (a door of the door map covers whole gaps)."""
    return {tree.space_parts(n)[:2] for n in names}


def _map_change(cabinet: Cabinet, function, names: list[str]) -> Change:
    try:
        codes = function(cabinet, _grid_cells(names))
    except ValueError as exc:
        return Change(message=str(exc))
    return _with_doors(cabinet, codes, cabinet.space_doors)


def merge_doors(cabinet: Cabinet, names: list[str]) -> Change:
    """One door instead of the doors of the door map on the chosen gaps (one row or one column)."""
    from . import door_map
    return _map_change(cabinet, door_map.merge, names)


def split_door(cabinet: Cabinet, names: list[str], how: str = "each") -> Change:
    """The door of the door map on the chosen gaps split into its gaps (``each``), its rows or its bays."""
    from . import door_map
    return _map_change(cabinet, lambda c, cells: door_map.split(c, cells, how), names)


def doors_of(cabinet: Cabinet, names: list[str]) -> list:
    """The door leaves (as built) that close any of the chosen spaces."""
    chosen = set(names)
    leaves = spaces(cabinet)
    found = []
    for leaf in cabinet.door_leaves():
        if leaf.track or leaf.axis != "X":
            continue
        x, _, z = leaf.position
        if set(_closed(leaves, (x, x + leaf.size[0], z, z + leaf.size[2]))) & chosen:
            found.append(leaf)
    return found


def door_setting(cabinet: Cabinet, names: list[str], key: str, value) -> Change:
    """The fit (``fit``: over the edges or inset) or the hinge edge (``hinge_side``) of the doors on the chosen
    spaces, as their own settings (part exceptions, like "This part"); a pair's two leaves alike."""
    from . import overrides as ov
    doors = doors_of(cabinet, names)
    if not doors:
        return Change(message=tr("There is no door on the chosen spaces."))
    if key == "hinge_side":
        if any(leaf.pair for leaf in doors):
            return Change(message=tr("Two doors meeting in the middle hang on their outer edges."))
        if len(doors) != 1:
            return Change(message=tr("Choose the spaces of one door to choose its hinge edge."))
        if value not in ov._hinge_sides(cabinet, doors[0]):
            return Change(message=tr("This door cannot hang on that edge: no fixed board runs along it."))
    if all(getattr(leaf, key) == value for leaf in doors):
        return Change(cabinet)
    try:
        return Change(ov.change(cabinet, [(leaf.role, key, value) for leaf in doors]))
    except ValueError as exc:
        return Change(message=str(exc))


def fittings(cabinet: Cabinet) -> list[tuple[str, tuple[float, float, float, float]]]:
    """(kind, box) of the rails, baskets and trouser racks in the gaps, for the window to draw."""
    from mobilya.domain.interior import slots
    boxes = {tree.space_parts(s.name)[:2]: s.box for s in spaces(cabinet) if s.grid}
    gaps = {(bay, gap): (x0, x1, z0, z1) for bay, gap, x0, x1, z0, z1 in cabinet.gaps()}
    return [(kind, boxes.get(cell) or gaps[cell]) for cell, kind in slots(cabinet).items() if cell in gaps]


def put_fitting(cabinet: Cabinet, names: list[str], kind: str) -> Change:
    """A hanging rail, a pull-out basket or a trouser rack in every chosen gap between the shelves (a gap holds one
    thing: a drawer there goes); not in a space of a split gap."""
    from mobilya.domain.interior import FITTING_NAMES
    if not names:
        return Change(message=tr("Choose one or more spaces first."))
    if any(tree.depth(n) for n in names):
        return Change(message=tr("A {fitting} goes into a whole gap between the shelves, not into a space of a split "
                                 "gap.", fitting=tr(FITTING_NAMES[kind]).lower()))
    found = {int(t.partition(":")[0]): t.partition(":")[2] for t in cabinet.gap_fittings}
    codes = {(bay + 1) * GAP_CODE + gap for bay, gap in _grid_cells(names)}
    for code in codes:
        found[code] = kind
    try:
        return Change(replace(cabinet, gap_fittings=tuple(f"{c}:{k}" for c, k in sorted(found.items())),
                              gap_drawers=tuple(c for c in cabinet.gap_drawers if c not in codes)))
    except ValueError as exc:
        return Change(message=str(exc))


def take_out(cabinet: Cabinet, names: list[str]) -> Change:
    """The drawers and the fittings in the chosen spaces out."""
    codes = {(bay + 1) * GAP_CODE + gap for bay, gap in _grid_cells(n for n in names if not tree.depth(n))}
    fittings_ = tuple(t for t in cabinet.gap_fittings if int(t.partition(":")[0]) not in codes)
    changed = remove_drawer(cabinet, names)
    if fittings_ == cabinet.gap_fittings:
        return changed
    base = changed.cabinet or cabinet
    try:
        return Change(replace(base, gap_fittings=fittings_))
    except ValueError as exc:
        return Change(message=str(exc))


@dataclass(frozen=True)
class Offer:
    """What the doors-and-drawers tools can do with the chosen spaces: tool -> "" (it can) or why it cannot."""
    why: dict
    door: object = None             # the one door on them (its leaf), for its fit and hinge edge
    hinges: tuple = ()              # the edges it can hang on
    doors: tuple = ()               # every door leaf on them (their fit)

    def can(self, tool: str) -> bool:
        return not self.why.get(tool, "")


def offer(cabinet: Cabinet, names: list[str]) -> Offer:
    """November 2026: which tool of the doors-and-drawers tab works on the chosen spaces, and why the others do not
    (shown on the tools, so a greyed one says what it waits for)."""
    from . import door_map
    from . import overrides as ov
    pick = tr("Choose one or more spaces first.")
    tools = ("door", "each", "pair", "single", "merge", "split", "rows", "columns", "remove", "drawer", "rail",
             "basket", "trouser", "out", "fit", "hinge")
    if not names:
        return Offer({tool: pick for tool in tools})
    why = {}
    built = fronts(cabinet)
    doors = doors_of(cabinet, names)
    with_door = {n for f in built if f.kind == "door" for n in f.spaces}
    with_drawer = {n for f in built if f.kind == "drawer" for n in f.spaces}
    codes, texts = _doors_on(cabinet, names)
    free = [n for n in names if n not in with_door]
    why["door"] = "" if len(free) == len(names) else tr("A chosen space has a door already: take it off first.")
    why["each"] = "" if free else tr("Every chosen space has a door already.")
    spans = {(leaf.role.rsplit("_", 1)[0] if leaf.pair else leaf.role) for leaf in doors}
    one = len(codes) + len(texts) == 1
    paired = any(leaf.pair for leaf in doors)
    why["pair"] = "" if one and not paired else tr("Choose the spaces of one door (of the door map or over spaces).") \
        if not one else tr("It is two doors already.")
    why["single"] = "" if one and paired else tr("Choose the spaces of two doors meeting in the middle.")
    cells = _grid_cells(names)
    map_doors = [(code, c) for code, c in door_map._doors(cabinet) if set(c) & cells]
    why["merge"] = "" if len(map_doors) >= 2 else tr("Choose the spaces of two or more doors of one row or column.")
    big = [(code, c) for code, c in map_doors if len(c) > 1]
    why["split"] = "" if big else tr("Choose a door over two or more gaps.")
    rows = [code for code, _ in big if gap_door_span(code)[2] != gap_door_span(code)[3]]
    columns = [code for code, _ in big if gap_door_span(code)[0] != gap_door_span(code)[1]]
    why["rows"] = "" if rows and columns else tr("Choose a door over several bays and several rows.")
    why["columns"] = "" if columns else tr("Choose a door over two or more bays.")
    why["remove"] = "" if codes or texts else tr("There is no door of the door map or over spaces on the chosen spaces "
                                               "(the bay's doors by their number are set in the form).")
    empty = [n for n in names if n not in with_drawer]
    why["drawer"] = "" if empty else tr("Every chosen space has a drawer already.")
    whole = not any(tree.depth(n) for n in names)
    for kind in ("rail", "basket", "trouser"):
        why[kind] = "" if whole else tr("A fitting goes into a whole gap between the shelves, not into a space of a "
                                        "split gap.")
    from mobilya.domain.interior import slots
    held = slots(cabinet)
    why["out"] = "" if (set(names) & with_drawer or any(cell in held for cell in cells)
                        or set(names) & set(cabinet.space_drawers)) else \
        tr("There is no drawer or fitting in the chosen spaces.")
    why["fit"] = "" if doors else tr("There is no door on the chosen spaces.")
    door, hinges = None, ()
    if len(spans) == 1 and doors and not paired:
        door, hinges = doors[0], tuple(ov._hinge_sides(cabinet, doors[0]))
    why["hinge"] = "" if door is not None else tr("Choose the spaces of one door (two doors meeting in the middle "
                                                  "hang on their outer edges).")
    return Offer(why, door, hinges, tuple(doors))


__all__ = ["Change", "FrontBox", "Offer", "Space", "add_door", "add_drawer", "door_setting", "doors_of", "fittings",
           "fronts", "merge", "merge_doors", "offer", "pair_door", "parent_of", "put_fitting", "remove_door",
           "remove_drawer", "set_sizes", "sizes_text", "spaces", "split", "split_door", "take_out"]
