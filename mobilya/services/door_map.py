"""Editing the door map (October 2026): what the form's buttons do to ``Cabinet.gap_doors``.

The map's cells are the gaps between the shelves, (bay, gap). A selection of cells becomes one door over the
rectangle they make (merged: one row across bays side by side, one column of gaps of a bay, or a block), a door on
every cell, or it merges, splits (into its gaps, its rows or its bays) and takes off the doors on it; a door may be
made a pair (two leaves meeting in its middle, hinged on its outer edges) and one door again. Each function returns the
new door codes; the form builds the cabinet with them, so whatever the cabinet refuses (a bay whose shelves do not meet
the door's edges, a bay with doors by their number) comes back with the cabinet's reason. A selection is taken as it
is: cells that do not make a rectangle are refused with the gaps it lacks, never widened behind the user's back. Doors
that are gone or now cover other gaps take their own settings (fit, hinge side, style …) with them
(``kept_overrides``). ``behind`` names the drawers a new door closes in front (an inner drawer is not what a drawer
under a door usually is, so the form says so); ``fit`` keeps what still fits when the shelves change and says what it
had to leave out. Pure Python.
"""
from dataclasses import replace

from mobilya.domain.cabinet import DOOR_ROLE, GAP_CODE, GAP_DOOR_BASE, GAP_DOOR_PAIR, GAP_PAIR_NUMBER, Cabinet, \
    gap_door_span
from mobilya.i18n import tr

TOLERANCE = 0.5


def _cells(cabinet: Cabinet) -> dict[tuple[int, int], tuple[float, float, float, float]]:
    return {(bay, gap): (x0, x1, z0, z1) for bay, gap, x0, x1, z0, z1 in cabinet.gaps()}


def _doors(cabinet: Cabinet) -> list[tuple[int, list[tuple[int, int]]]]:
    """(code, cells) of every door of the map."""
    result = []
    for code, span in zip(cabinet.gap_doors, cabinet.gap_door_spans()):
        result.append((code, cabinet.gap_door_cells(span) or []))
    return result


def _named(cells) -> str:
    """"bay 2 gap 3, bay 2 gap 4" for a message."""
    return ", ".join(tr("bay {bay} gap {gap}", bay=bay + 1, gap=gap) for bay, gap in sorted(cells))


def span_of(cabinet: Cabinet, selection) -> tuple[int, int, int, int]:
    """The door over the rectangle the selected cells make: (first bay, last bay, lowest gap, highest gap), the gaps
    those of its first bay. Refused when the cells do not make a rectangle the shelves of every bay meet, or when the
    rectangle would take in gaps that are not selected (an L or a diagonal selection)."""
    cells = _cells(cabinet)
    chosen = [cell for cell in selection if cell in cells]
    if not chosen:
        raise ValueError(tr("Select one or more gaps on the door map."))
    b0, b1 = min(bay for bay, _ in chosen), max(bay for bay, _ in chosen)
    low = min(cells[cell][2] for cell in chosen)
    high = max(cells[cell][3] for cell in chosen)
    first = [gap for (bay, gap), (_, _, z0, z1) in cells.items()
             if bay == b0 and z0 >= low - TOLERANCE and z1 <= high + TOLERANCE]
    if not first:
        raise ValueError(tr("The selected gaps do not make a rectangle for one door."))
    span = (b0, b1, min(first), max(first))
    covered = cabinet.gap_door_cells(span)
    if covered is None or not set(chosen) <= set(covered):
        raise ValueError(tr("The selected gaps do not make a rectangle for one door: the shelves of the bays side by "
                            "side must meet its top and bottom."))
    missing = set(covered) - set(chosen)
    if missing:
        raise ValueError(tr("The selected gaps do not make a rectangle for one door: select {cells} too, or fewer "
                            "gaps.", cells=_named(missing)))
    return span


def add_merged(cabinet: Cabinet, selection) -> tuple[int, ...]:
    """One door over the selected gaps (Ctrl+click several, then add)."""
    span = span_of(cabinet, selection)
    cells = set(cabinet.gap_door_cells(span) or ())
    if any(cells & set(door_cells) for _, door_cells in _doors(cabinet)):
        raise ValueError(tr("A selected gap has a door already: use Merge to make one door of them."))
    return tuple(sorted(set(cabinet.gap_doors) | {Cabinet.gap_door_code(*span)}))


def add_each(cabinet: Cabinet, selection) -> tuple[int, ...]:
    """A door on every selected gap that has none."""
    taken = {cell for _, cells in _doors(cabinet) for cell in cells}
    new = {Cabinet.gap_door_code(bay, bay, gap, gap) for bay, gap in selection if (bay, gap) not in taken}
    if not new:
        raise ValueError(tr("Every selected gap has a door already."))
    return tuple(sorted(set(cabinet.gap_doors) | new))


def merge(cabinet: Cabinet, selection) -> tuple[int, ...]:
    """One door instead of the selected doors (and gaps) of one row or one column."""
    span = span_of(cabinet, selection)
    cells = set(cabinet.gap_door_cells(span) or ())
    kept = []
    for code, door_cells in _doors(cabinet):
        if not set(door_cells) & cells:
            kept.append(code)
        elif not set(door_cells) <= cells:
            raise ValueError(tr("A door reaches out of the selection; select all of its gaps to merge it."))
    if len(cells) < 2:
        raise ValueError(tr("Select two or more doors (or gaps) to make one door of them."))
    if any(set(door_cells) == cells for _, door_cells in _doors(cabinet)):
        raise ValueError(tr("The selected gaps are one door already; select its neighbours too to merge them."))
    return tuple(sorted(set(kept) | {Cabinet.gap_door_code(*span)}))


def _pieces(cabinet: Cabinet, code: int, cells: list, how: str) -> list[int]:
    """The doors a door over ``cells`` splits into: one on each gap (``each``), one for each row of gaps across its
    bays (``rows``) or one in each of its bays (``columns``); [code] when it does not split that way."""
    b0, b1, g0, g1 = gap_door_span(code)
    if how == "columns":
        if b0 == b1:
            return [code]
        found = []
        for bay in range(b0, b1 + 1):
            gaps = [gap for b, gap in cells if b == bay]
            found.append(Cabinet.gap_door_code(bay, bay, min(gaps), max(gaps)))
        return found
    if how == "rows":
        if g0 == g1:
            return [code]
        found = []
        for gap in range(g0, g1 + 1):
            if cabinet.gap_door_cells((b0, b1, gap, gap)) is None:
                raise ValueError(tr("The shelves of bays {first}–{last} do not meet in rows; split the door into its "
                                    "gaps or into its bays.", first=b0 + 1, last=b1 + 1))
            found.append(Cabinet.gap_door_code(b0, b1, gap, gap))
        return found
    return [Cabinet.gap_door_code(bay, bay, gap, gap) for bay, gap in cells] if len(cells) > 1 else [code]


def split(cabinet: Cabinet, selection, how: str = "each") -> tuple[int, ...]:
    """Every selected door over several gaps becomes a door on each of its gaps (``each``), on each of its rows
    (``rows``: across its bays) or in each of its bays (``columns``)."""
    codes, changed, touched = [], False, False
    for code, cells in _doors(cabinet):
        if set(cells) & set(selection):
            touched = True
            pieces = _pieces(cabinet, code, cells, how)
            changed |= pieces != [code]
            codes += pieces
        else:
            codes.append(code)
    if not changed:
        if not touched:
            raise ValueError(tr("There is no door on the selected gaps to split."))
        if how == "rows":
            raise ValueError(tr("The selected door is one row high; there are no rows to split it into."))
        if how == "columns":
            raise ValueError(tr("The selected door is in one bay; there are no bays to split it into."))
        raise ValueError(tr("Select a door over two or more gaps to split it."))
    return tuple(sorted(set(codes)))


def remove(cabinet: Cabinet, selection) -> tuple[int, ...]:
    """The selected doors off the map."""
    kept = [code for code, cells in _doors(cabinet) if not set(cells) & set(selection)]
    if len(kept) == len(cabinet.gap_doors):
        raise ValueError(tr("There is no door on the selected gaps."))
    return tuple(sorted(kept))


def pair(cabinet: Cabinet, selection, two: bool) -> tuple[int, ...]:
    """The selected door made a pair of doors (``two``) or one door again."""
    doors = [(code, cells) for code, cells in _doors(cabinet) if set(cells) & set(selection)]
    if len(doors) != 1:
        raise ValueError(tr("Select one door of the map to make it two doors or one."))
    code, cells = doors[0]
    span = gap_door_span(code)
    return tuple(sorted((set(cabinet.gap_doors) - {code}) | {Cabinet.gap_door_code(*span, pair=two)}))


def roles(cabinet: Cabinet, codes) -> set[str]:
    """The roles of the doors these codes make (both leaves of a pair)."""
    return set(_role_spans(cabinet, codes))


def _role_spans(cabinet: Cabinet, codes) -> dict[str, tuple]:
    """role -> span of the doors these codes make (both leaves of a pair)."""
    found = {}
    for code in codes:
        span = gap_door_span(code)
        b0, _, g0, _ = span
        found[cabinet.door_identity(b0, GAP_DOOR_BASE + g0 - 1)[1]] = span
        if code >= GAP_DOOR_PAIR:
            found[cabinet.door_identity(b0, GAP_DOOR_BASE + g0 - 1 + GAP_PAIR_NUMBER)[1]] = span
    return found


def kept_overrides(cabinet: Cabinet, codes) -> tuple:
    """The cabinet's exceptions without those of map doors that are gone or now cover other gaps (a door's role is its
    lowest left gap, so a merged or split door may keep a role: it starts from the cabinet's settings all the same)."""
    before, after = _role_spans(cabinet, cabinet.gap_doors), _role_spans(cabinet, codes)
    return tuple(o for o in cabinet.overrides
                 if not (DOOR_ROLE.fullmatch(o.role) and o.role in before and after.get(o.role) != before[o.role]))


def behind(cabinet: Cabinet, codes) -> list[tuple[int, int]]:
    """(bay, gap) of the drawers between the shelves that the doors these codes make close in front and that stood
    free before: they become inner drawers behind the door (set back, no handle, the front inside the opening)."""
    after = set()
    for code in codes:
        after |= set(cabinet.gap_door_cells(gap_door_span(code)) or ())
    return sorted((set(cabinet.gap_drawer_slots()) & after) - cabinet.gap_door_slots())


def behind_text(cells) -> str:
    """What the form says when drawers end up behind doors ("" for none)."""
    if not cells:
        return ""
    return tr("The drawer in {cells} stands behind the door: an inner drawer, set back from the door, without a handle "
              "and with its front inside the opening. For a drawer with its own front under a door, leave its gap out "
              "of the door.", cells=_named(cells))


def fit(base: Cabinet, doors=(), drawers=(), fittings=(), space_doors=(), space_drawers=()
        ) -> tuple[Cabinet, list[tuple[str, str]]]:
    """The cabinet ``base`` (built without its door map, gap drawers and fittings, and without the doors and drawers
    of the split spaces) with every map door and door over spaces, then every drawer and fitting that still fits, one
    by one; and (field, why) for each one left out. Shelves or bays that change leave out only what no longer fits
    instead of the whole map."""
    cabinet, dropped = base, []
    for field, items in (("gap_doors", doors), ("space_doors", space_doors), ("gap_drawers", drawers),
                         ("space_drawers", space_drawers), ("gap_fittings", fittings)):
        kept: list = []
        for item in items:
            try:
                replace(cabinet, **{field: tuple(kept) + (item,)})
            except ValueError as exc:
                dropped.append((field, _dropped(field, item) + ": " + str(exc)))
                continue
            kept.append(item)
        cabinet = replace(cabinet, **{field: tuple(kept)})
    return cabinet, dropped


def _dropped(field: str, item) -> str:
    if field in ("space_doors", "space_drawers"):
        from mobilya.domain import interior_tree
        front = interior_tree.parse_front(item)
        where = interior_tree.label(front.space) + (f"–{front.last}" if front.last else "")
        if field == "space_doors":
            return tr("The door over {cells} was taken off", cells=where)
        return tr("The drawer in {cells} was taken out", cells=where)
    if field == "gap_doors":
        b0, b1, g0, g1 = gap_door_span(item)
        if b0 == b1:
            return tr("The door over {cells} was taken off", cells=_named({(b0, g0), (b0, g1)}))
        return tr("The door over bays {first}–{last} was taken off", first=b0 + 1, last=b1 + 1)
    code = int(str(item).partition(":")[0])
    cells = _named({(code // GAP_CODE - 1, code % GAP_CODE)})
    if field == "gap_drawers":
        return tr("The drawer in {cells} was taken out", cells=cells)
    return tr("The fitting in {cells} was taken out", cells=cells)
