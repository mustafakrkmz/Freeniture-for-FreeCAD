"""Production part IDs: ``<project>-<cabinet or piece>-<part>``, e.g. ``M1-D3-07``.

The IDs are short, ASCII and stable. Nothing depends on list order:

- the project code is the user's (stored in the FreeCAD document, default ``M1``);
- a cabinet is ``D<n>``, a solid-wood piece ``S<n>`` and a bound part ``B<n>`` (stage BP1; its copies are the
  parts ``01``, ``02`` …); ``n`` is the object's own
  ``ProductionNumber``, given once at creation from a per-document counter that never goes down
  (so a deleted cabinet's number is never given again, see ``assign_numbers``). It never changes,
  even when the cabinet is renamed or another cabinet is deleted. Files made before the counter
  keep the numbers of their internal FreeCAD names (``Cabinet`` → 1, ``Cabinet001`` → 2 …),
  frozen on upgrade; worktop boards are ``WT``; the sheets of the router plan ``SH<nn>``;
- the part number comes from the part's stable role through the fixed table below, so a shelf
  keeps its number when a door is added or the shelves, doors or drawers of another bay change,
  and O1/O2 overrides keyed by role keep their part.

Cabinet part numbers (two digits for single parts, three for counted ones, four for the parts of a bay)::

    01 left side      02 right side     03 bottom         04 top            05 back
    06 plinth         07 corner end     08 blind panel    09 corner filler
    10 bottom (arm B) 11 top (arm B)    12 back (arm B)   13 plinth (arm B)
    14/15/16 filler left/right/top      17/18/19 their cleats
    2k partition k    3b back rail of bay b    4b fixed middle panel (divider) of bay b
    1nn shelf nn      2nn shelf nn (arm B)     3nn shelf nn cleat
    1bnn shelf nn of bay b (cabinets with partitions: every bay counts its own shelves, b 1–5)
    5nn door nn (framed: 5nnL/5nnR stiles, 5nnB/5nnT rails, 5nnP centre panel); 503/504 the doors over an
        appliance niche
    6nn drawer nn front      7nnL/7nnR/7nnF/7nnK/7nnM drawer nn box: sides, inner front, back, bottom
    5bnn, 6bnn, 7bnnX the same for door/drawer nn of bay b (cabinets with partitions: every bay counts its own)
    81 appliance support board   82 board between the niches   83 board above the appliance
    84 blind panel below the appliance   85 back above the appliance   86 appliance front panel (stage K)
    87 front top rail   88 back top rail (instead of the top under a sink or hob)
    89/90 decor end panel left/right   91 decor back panel (stage K+)
    92 plinth at the back   06k plinth support k (November 2026)

Solid-wood part numbers::

    01–04 legs (front left, front right, back right, back left)   05/06 back legs left/right
    07/08 trestle posts left/right   71/72 trestle feet   73/74 trestle bearers   75/76 chair arms   77/78 arm posts
    11–14 aprons (front, right, back, left)    15–18 seat rails (front, right, back, left)
    21–25 stretchers (front, right, back, left, middle)
    31/32 back rails bottom/top   1nn top plank nn   2nn shelf slat nn   3nn seat plank nn
    4nn back slat nn   5nn back rail nn   91 wooden buttons   92 corner blocks
    W<rail><leg>k wedge k of a wedged tenon (W24011: wedge 1 of the left stretcher in the front left leg)
    K<rail><leg> the key of a keyed (tusk) tenon (stage D+)

A role outside the tables (a future part type) keeps its role in capitals, so it still has a
unique, readable ID. Pure Python: no FreeCAD, no Qt.
"""
import re
from typing import Iterable

DEFAULT_PROJECT_CODE = "M1"
MAX_PROJECT_CODE = 8
CABINET_UNIT = "D"
SOLID_UNIT = "S"
WORKTOP_UNIT = "WT"
SHEET_UNIT = "SH"          # E+: a sheet of the router plan, e.g. M1-SH03 (a sheet, not a part)
BOUND_UNIT = "B"           # BP1: a bound part, e.g. M1-B2-01 (its copies are the parts 01, 02 …)

_CABINET_FIXED = {
    "left": "01", "right": "02", "bottom": "03", "top": "04", "back": "05", "plinth": "06",
    "corner_end": "07", "blind_panel": "08", "corner_filler": "09",
    "bottom_b": "10", "top_b": "11", "back_b": "12", "plinth_b": "13",
    "filler_left": "14", "filler_right": "15", "filler_top": "16",
    "filler_left_cleat": "17", "filler_right_cleat": "18", "filler_top_cleat": "19",
    "back_rail": "31", "divider": "41",
}
# Stage K: appliance cabinets and slots (added after the table above, whose numbers never change).
_CABINET_FIXED.update({"niche_floor": "81", "niche_shelf": "82", "niche_top": "83", "niche_blind": "84",
                       "back_upper": "85", "appliance_front": "86"})
_CABINET_FIXED.update({"top_rail_front": "87", "top_rail_back": "88"})   # the rails replacing the top under a cut-out
_CABINET_FIXED.update({"end_panel_left": "89", "end_panel_right": "90", "end_panel_back": "91"})   # stage K+
_CABINET_FIXED.update({"plinth_back": "92"})       # November 2026: the plinth at the back
_CABINET_FIXED.update({"front_rail": "93", "headboard": "94"})     # November 2026: a table's or bed's rail, a headboard
_FRAME = {"stile_l": "L", "stile_r": "R", "rail_b": "B", "rail_t": "T", "panel": "P"}
_DRAWER_BOX = {"side_l": "L", "side_r": "R", "front": "F", "back": "K", "bottom": "M"}
# Every pattern gets the matched groups as text; "bay" is the bay digit of a cabinet with partitions.
_CABINET_COUNTED = (
    (re.compile(r"partition_(\d+)"), lambda n: f"2{int(n)}"),
    (re.compile(r"back_(\d+)"), lambda n: f"05{int(n)}"),        # November 2026: the pieces of a split back
    (re.compile(r"plinth_support_(\d+)"), lambda n: f"06{int(n)}"),     # November 2026: plinth supports
    (re.compile(r"back_rail_(\d+)"), lambda n: f"3{int(n)}"),
    (re.compile(r"divider_(\d+)"), lambda n: f"4{int(n)}"),
    (re.compile(r"shelf_(\d+)"), lambda n: f"1{int(n):02d}"),
    (re.compile(r"shelf_b(\d)_(\d+)"), lambda b, n: f"1{b}{int(n):02d}"),
    (re.compile(r"shelf_(\d+)_b"), lambda n: f"2{int(n):02d}"),
    (re.compile(r"shelf_(\d+)_cleat"), lambda n: f"3{int(n):02d}"),
    (re.compile(r"door_(\d+)"), lambda n: f"5{int(n):02d}"),
    (re.compile(r"door_(\d+)_(stile_l|stile_r|rail_b|rail_t|panel)"), lambda n, s: f"5{int(n):02d}{_FRAME[s]}"),
    (re.compile(r"drawer_(\d+)_face"), lambda n: f"6{int(n):02d}"),
    (re.compile(r"drawer_(\d+)_(side_l|side_r|front|back|bottom)"), lambda n, s: f"7{int(n):02d}{_DRAWER_BOX[s]}"),
    (re.compile(r"door_b(\d)_(\d+)"), lambda b, n: f"5{b}{int(n):02d}"),
    (re.compile(r"door_b(\d)_(\d+)_(stile_l|stile_r|rail_b|rail_t|panel)"),
     lambda b, n, s: f"5{b}{int(n):02d}{_FRAME[s]}"),
    (re.compile(r"drawer_b(\d)_(\d+)_face"), lambda b, n: f"6{b}{int(n):02d}"),
    (re.compile(r"drawer_b(\d)_(\d+)_(side_l|side_r|front|back|bottom)"),
     lambda b, n, s: f"7{b}{int(n):02d}{_DRAWER_BOX[s]}"),
)
_SOLID_FIXED = {
    "leg_fl": "01", "leg_fr": "02", "leg_br": "03", "leg_bl": "04", "back_leg_l": "05", "back_leg_r": "06",
    "apron_front": "11", "apron_right": "12", "apron_back": "13", "apron_left": "14",
    "seat_rail_front": "15", "seat_rail_right": "16", "seat_rail_back": "17", "seat_rail_left": "18",
    "stretcher_front": "21", "stretcher_right": "22", "stretcher_back": "23", "stretcher_left": "24",
    "stretcher_middle": "25", "back_rail_bottom": "31", "back_rail_top": "32", "button": "91", "corner_block": "92",
    # Stage D+: trestle posts, feet and bearers, chair arms and arm supports.
    "post_l": "07", "post_r": "08", "foot_l": "71", "foot_r": "72", "bearer_l": "73", "bearer_r": "74",
    "arm_l": "75", "arm_r": "76", "arm_post_l": "77", "arm_post_r": "78",
}
_SOLID_COUNTED = (
    (re.compile(r"top_(\d+)"), "1"), (re.compile(r"shelf_(\d+)"), "2"), (re.compile(r"seat_(\d+)"), "3"),
    (re.compile(r"back_slat_(\d+)"), "4"), (re.compile(r"back_rail_(\d+)"), "5"),
)


def _fallback(role: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", role.upper()) or "X"


_SPLIT_BOARD = re.compile(r"(upright|ishelf)_b(\d+)g(\d+)((?:_\d+)*)_(\d+)")


def _split_code(match: re.Match) -> str:
    """November 2026: an intermediate upright (U) or shelf (H) of a split gap: its bay and gap, the path below the gap
    (S…) and its number (N…), after its family's digit (2 the uprights, 1 the shelves): ``upright_b1g2_1`` ->
    2U1G2N1, ``ishelf_b1g2_1_2`` -> 1H1G2S1N2."""
    kind, bay, gap, path, number = match.groups()
    steps = "".join(f"S{n}" for n in path.split("_") if n)
    return f"{'2U' if kind == 'upright' else '1H'}{int(bay)}G{int(gap)}{steps}N{int(number)}"


_SPACE_FRONT = re.compile(r"(door|drawer)_s_b(\d+)g(\d+)((?:_\d+)+)(?:to(\d+))?(_r)?"
                          r"(?:_(stile_l|stile_r|rail_b|rail_t|panel|face|side_l|side_r|front|back|bottom))?")


def _space_code(match: re.Match) -> str:
    """Stage 4: a door over spaces of a split (D…, the last space T…, the right leaf of a pair Y, a frame part's
    letter), a drawer's front (F…) or a box part (B… and its letter), after the family's digit like the other doors
    (5), fronts (6) and boxes (7): ``door_s_b1g2_1_2to3`` -> 5D1G2S1S2T3, ``drawer_s_b1g2_1_side_l`` -> 7B1G2S1L."""
    kind, bay, gap, path, last, right, part = match.groups()
    steps = "".join(f"S{n}" for n in path.split("_") if n)
    where = f"{int(bay)}G{int(gap)}{steps}"
    if kind == "door":
        return f"5D{where}" + (f"T{int(last)}" if last else "") + ("Y" if right else "") + \
            (_FRAME[part] if part in _FRAME else "")
    if part in (None, "face"):
        return f"6F{where}"
    return f"7B{where}{_DRAWER_BOX.get(part, '')}"


def part_code(role: str) -> str:
    """The cabinet part number of a role (see the module table)."""
    if role in _CABINET_FIXED:
        return _CABINET_FIXED[role]
    split = _SPLIT_BOARD.fullmatch(role)
    if split:
        return _split_code(split)
    space = _SPACE_FRONT.fullmatch(role)
    if space:
        return _space_code(space)
    for pattern, code in _CABINET_COUNTED:
        match = pattern.fullmatch(role)
        if match:
            return code(*match.groups())
    return _fallback(role)


_SOLID_EXTRA = re.compile(r"(wedge|key)_(.+?)_((?:leg|back_leg|post)_[a-z]+)(?:_(\d+))?")


def solid_part_code(role: str) -> str:
    """The solid-wood part number of a role (see the module table)."""
    if role in _SOLID_FIXED:
        return _SOLID_FIXED[role]
    extra = _SOLID_EXTRA.fullmatch(role)
    if extra:                       # D+: wedges and keys are numbered by their rail and leg
        kind, rail, host, index = extra.groups()
        return ("W" if kind == "wedge" else "K") + solid_part_code(rail) + solid_part_code(host) + (index or "")
    for pattern, block in _SOLID_COUNTED:
        match = pattern.fullmatch(role)
        if match:
            return f"{block}{int(match.group(1)):02d}"
    return _fallback(role)


def clean_project_code(text: str | None) -> str:
    """Upper-case ASCII letters and digits, at most 8; empty → the default ``M1``."""
    folded = (text or "").translate(str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")).upper()
    code = re.sub(r"[^A-Z0-9]", "", folded)[:MAX_PROJECT_CODE]
    return code or DEFAULT_PROJECT_CODE


def name_number(name: str, base: str) -> int | None:
    """FreeCAD's unique names: ``Cabinet`` → 1, ``Cabinet001`` → 2; anything else → None."""
    match = re.fullmatch(re.escape(base) + r"(\d*)", name or "")
    if not match:
        return None
    return int(match.group(1)) + 1 if match.group(1) else 1


def _name_rule_numbers(names: list[str], base: str, fixed: dict[str, int] | None) -> dict[str, int]:
    numbers: dict[str, int] = {}
    for name, number in (fixed or {}).items():
        if name in names and number and number not in numbers.values():
            numbers[name] = int(number)
    for name in names:
        if name in numbers:
            continue
        number = name_number(name, base)
        if number is not None and number not in numbers.values():
            numbers[name] = number
    for name in names:
        if name not in numbers:
            numbers[name] = max(numbers.values(), default=0) + 1
    return numbers


def unit_codes(names: Iterable[str], base: str, letter: str, fixed: dict[str, int] | None = None) -> dict[str, str]:
    """``{internal name: "D<n>"}``; names FreeCAD did not make get the next free numbers.

    ``fixed`` numbers (the ``ProductionNumber`` an imported project keeps) win over the names.
    """
    numbers = _name_rule_numbers(list(dict.fromkeys(names)), base, fixed)
    return {name: f"{letter}{number}" for name, number in numbers.items()}


def assign_numbers(names: Iterable[str], base: str, stored: dict[str, int] | None,
                   counter: int | None) -> tuple[dict[str, int], int]:
    """Persistent unit numbers (E+): ``({internal name: number}, next number to give)``.

    ``names`` are the cabinets (or pieces) in document order, ``stored`` their ``ProductionNumber``
    and ``counter`` the document's next number, which never goes down (``None``: a file made before
    the counter existed). A deleted cabinet's number is never given again, even when FreeCAD reuses
    its internal name, because new cabinets take the counter instead of the name rule.

    - Older file (no counter): the numbers the IDs already had (stored ones, else the name rule),
      so nothing printed before changes; the counter starts after the highest one.
    - Otherwise every stored number is kept; a repeated number (a FreeCAD copy) stays with the
      first object and the copy, like an object without a number, takes the counter.
    """
    names = list(dict.fromkeys(names))
    stored = {name: int(number or 0) for name, number in (stored or {}).items()}
    if counter is None:
        numbers = _name_rule_numbers(names, base, stored)
        return numbers, max(numbers.values(), default=0) + 1
    numbers = {}
    for name in names:
        number = stored.get(name, 0)
        if number > 0 and number not in numbers.values():
            numbers[name] = number
    following = max([int(counter), *(number + 1 for number in numbers.values())])
    for name in names:
        if name not in numbers:
            numbers[name] = following
            following += 1
    return numbers, following


def cabinet_codes(names: Iterable[str], fixed: dict[str, int] | None = None) -> dict[str, str]:
    return unit_codes(names, "Cabinet", CABINET_UNIT, fixed)


def piece_codes(names: Iterable[str], fixed: dict[str, int] | None = None) -> dict[str, str]:
    return unit_codes(names, "SolidPiece", SOLID_UNIT, fixed)


def bound_codes(names: Iterable[str], fixed: dict[str, int] | None = None) -> dict[str, str]:
    """BP1: ``{internal name: "B<n>"}`` of the bound parts (``n`` their ProductionNumber)."""
    return unit_codes(names, "BoundPart", BOUND_UNIT, fixed)


def bound_part_code(role: str) -> str:
    """BP1: the copy ``bound_3_02`` → ``02`` (the part number within its bound part ``B3``)."""
    match = re.fullmatch(r"bound_\d+_(\d+)", role or "")
    return f"{int(match.group(1)):02d}" if match else _fallback(role)


def fixed_numbers(models: Iterable[dict]) -> dict[str, int]:
    """``{name: ProductionNumber}`` of inspected models that carry one (imported projects)."""
    return {m.get("name", ""): int(m["number"]) for m in models if m.get("number")}


def next_cabinet_code(names: Iterable[str], fixed: dict[str, int] | None = None) -> str:
    """The code a cabinet still in the form (not in the model yet) would most likely get."""
    taken = cabinet_codes(names, fixed)
    numbers = [int(code[len(CABINET_UNIT):]) for code in taken.values()]
    return f"{CABINET_UNIT}{max(numbers, default=0) + 1}"


def production_id(project: str, unit: str, part: str) -> str:
    return "-".join(bit for bit in (project, unit, part) if bit)


def worktop_id(project: str, role: str) -> str:
    """``worktop_2`` → ``M1-WT-02``."""
    match = re.fullmatch(r"worktop_(\d+)", role or "")
    return production_id(project, WORKTOP_UNIT, f"{int(match.group(1)):02d}" if match else _fallback(role))


def sheet_id(project: str, number: int) -> str:
    """``M1-SH03``: the third sheet of the router plan (E+); same form as a unit ID."""
    return production_id(project, f"{SHEET_UNIT}{int(number):02d}", "")


def join_ids(ids: Iterable[str]) -> str:
    """IDs of grouped parts, in a natural order, without repeats."""
    unique = list(dict.fromkeys(bit.strip() for item in ids if item for bit in item.split(",") if bit.strip()))
    return ", ".join(sorted(unique, key=_natural))


def _natural(text: str) -> list:
    return [int(bit) if bit.isdigit() else bit for bit in re.split(r"(\d+)", text)]


def compact_ids(text: str) -> str:
    """``M1-D1-101, M1-D1-102, M1-D2-101`` → ``M1-D1-101/102 · M1-D2-101`` for tables and labels."""
    groups: dict[str, list[str]] = {}
    for item in (bit.strip() for bit in (text or "").split(",")):
        if not item:
            continue
        unit, _, part = item.rpartition("-")
        groups.setdefault(unit, []).append(part)
    return " · ".join(f"{unit}-{'/'.join(parts)}" if unit else "/".join(parts) for unit, parts in groups.items())
