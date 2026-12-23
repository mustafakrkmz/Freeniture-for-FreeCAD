"""Guillotine sheet nesting (panel-saw friendly), with kerf, edge trim and grain.

Sheet coordinates: X along the sheet length (grain direction), Y along its width.
Every split is a straight through-cut of the containing rectangle, so the plan can
be executed on a panel saw. Heuristic: best short side fit, shorter-leftover split.

E++ ``method="free"`` is for a router, which needs no through-cuts: maximal free rectangles
(MaxRects; best short side fit, best area fit and bottom-left, each with three sort orders; the
plan with the fewest sheets wins, then the one whose parts reach least far along the sheets, so
the offcuts stay long; the guillotine plan competes too), so small parts go into the spaces
between large ones on every open sheet. A part may carry holes (``holes``: the through
cut-outs of a worktop): their drop is free space, so a small part of the same board can be
nested inside it (part-in-part), at least the gap away from the cut-out's edges. Every part is
inflated by the gap on its right and top, so parts placed apart by the algorithm are at least
the gap apart. ``layout_problems`` checks a finished layout geometrically: every part inside the
trimmed sheet, every two parts at least the gap apart unless one lies inside a hole of the other
with the gap all round.

Offcuts and goals (November 2026): the saw plan is tried in several ways (the order of the parts, how a part picks its
place and how the rest is split, the first or the fullest sheet) and the best for the catalogue's ``nest_goal`` is
kept: always the fewest sheets to buy first, then "waste" (the least that is neither a part nor an offcut worth keeping)
or "offcut" (the biggest offcut, then the most offcut, in the fewest pieces). Today's single plan is the first try, so
a tie keeps it. ``offcuts`` gives the rests of a layout worth keeping (at least MIN_OFFCUT_LENGTH × MIN_OFFCUT_WIDTH);
``summary`` the parts, offcuts and waste of a plan.

Stock (October 2026): ``stock`` lists the workshop's own pieces (``services.stock.StockItem``: offcuts and whole
sheets, each with its code). The saw plan opens them before a new sheet is bought: offcuts first (the smallest that
takes the part), then the stock's whole sheets, then new sheets of the catalogue's size. An offcut was cut clean on
every side and has no edge trim. A layout keeps the code of the piece it is cut from (``stock_code``, "" for a sheet
to buy). With stock the router plan is the saw plan too (its parts are the kerf apart); its offcuts keep a trim
(``offcut_trim``), the cutter must stay on the board.

Several sizes (December 2026): a board bought in more than one sheet size (``SheetMaterial.others``) is planned on each
of them; every sheet then goes down to the cheapest size that still takes its parts, and the plan that costs least is
kept (by the prices when every size has one, else by the area bought).
"""
from copy import deepcopy
from dataclasses import dataclass, field, replace
from functools import lru_cache
from itertools import product
import math
from typing import Callable, Iterable

from mobilya.domain.material_names import shown as material_label
from mobilya import i18n
from mobilya.services.cutlist import CutlistRow
from mobilya.services.materials import Catalog, _key

EPS = 1e-6
GOALS = ("waste", "offcut")                     # November 2026: what the saw plan makes the most of
MIN_OFFCUT_LENGTH, MIN_OFFCUT_WIDTH = 300.0, 100.0      # mm: a smaller rest of a sheet is waste


@dataclass(frozen=True)
class Piece:
    label: str
    length: float
    width: float
    can_rotate: bool
    grain: str = ""
    key: str = ""            # the part's production ID (E+: sheet programs find the part again)


@dataclass(frozen=True)
class Placement:
    label: str
    x: float
    y: float
    size_x: float
    size_y: float
    rotated: bool
    key: str = ""            # production ID of the placed part ("" without IDs)


@dataclass
class SheetLayout:
    material: str
    thickness: float
    sheet_length: float
    sheet_width: float
    trim: float
    kerf: float
    price: float = 0.0
    placements: list[Placement] = field(default_factory=list)
    _free: list[tuple[float, float, float, float]] = field(default_factory=list, repr=False)
    stock_code: str = ""                 # the stock piece it is cut from ("": a new sheet to buy)
    offcut: bool = False                 # that piece is an offcut of an earlier cut

    @property
    def used_area(self) -> float:
        return sum(p.size_x * p.size_y for p in self.placements)

    @property
    def utilization(self) -> float:
        return self.used_area / (self.sheet_length * self.sheet_width)


@dataclass
class NestingResult:
    layouts: list[SheetLayout]
    oversized: list[str]
    method: str = "guillotine"           # E++: "guillotine" or "free"
    inner: dict = field(default_factory=dict)    # E++: part key → key of the part it is nested in (part-in-part)

    def sheet_counts(self) -> dict[tuple[str, float], int]:
        counts: dict[tuple[str, float], int] = {}
        for layout in self.layouts:
            key = (layout.material, layout.thickness)
            counts[key] = counts.get(key, 0) + 1
        return counts

    def to_buy(self) -> dict[tuple[str, float], int]:
        """New sheets per (material, thickness): the layouts not cut from a stock piece."""
        counts: dict[tuple[str, float], int] = {}
        for layout in self.layouts:
            if not layout.stock_code:
                key = (layout.material, layout.thickness)
                counts[key] = counts.get(key, 0) + 1
        return counts


def _orientations(piece: Piece) -> list[tuple[float, float, bool]]:
    if piece.can_rotate:
        options = [(piece.length, piece.width, False)]
        if abs(piece.length - piece.width) > EPS:
            options.append((piece.width, piece.length, True))
        return options
    # Grain must follow the sheet length (X).
    return [(piece.width, piece.length, True)] if piece.grain == "width" else [(piece.length, piece.width, False)]


def _fit_score(rule: str, fw: float, fh: float, size_x: float, size_y: float) -> tuple:
    short, long = sorted((fw - size_x, fh - size_y))
    if rule == "long":
        return (long, short)
    if rule == "area":
        return (fw * fh - size_x * size_y, short)
    return (short, long)


def _place(layout: SheetLayout, piece: Piece, score: str = "short", split: str = "shorter") -> bool:
    """Guillotine: the free rectangle the piece fits best (``score``), the rest cut in two (``split``)."""
    best = None
    options = _orientations(piece)          # November 2026: once, not once per free rectangle
    for index, (fx, fy, fw, fh) in enumerate(layout._free):
        for size_x, size_y, rotated in options:
            if size_x <= fw + EPS and size_y <= fh + EPS:
                value = _fit_score(score, fw, fh, size_x, size_y)
                if best is None or value < best[0]:
                    best = (value, index, size_x, size_y, rotated)
    if best is None:
        return False
    _, index, size_x, size_y, rotated = best
    fx, fy, fw, fh = layout._free.pop(index)
    layout.placements.append(Placement(piece.label, fx, fy, size_x, size_y, rotated, piece.key))
    kerf = layout.kerf
    right_w, top_h = fw - size_x - kerf, fh - size_y - kerf
    across = {"shorter": fw - size_x < fh - size_y, "longer": fw - size_x >= fh - size_y,
              "area": size_x * (fh - size_y) < (fw - size_x) * size_y}[split]
    if across:
        candidates = [(fx + size_x + kerf, fy, right_w, size_y), (fx, fy + size_y + kerf, fw, top_h)]
    else:
        candidates = [(fx + size_x + kerf, fy, right_w, fh), (fx, fy + size_y + kerf, size_x, top_h)]
    layout._free.extend(rect for rect in candidates if rect[2] > EPS and rect[3] > EPS)
    return True


# Holes of a placed part: (key, x, y, size_x, size_y, rotated) → rectangles (x0, y0, x1, y1) on the sheet whose
# drop comes free when the part is machined (E++ part-in-part).
HolesOf = Callable[[str, float, float, float, float, bool], list]


def _no_holes(*_args) -> list:
    return []


def _split(free: tuple[float, float, float, float], used: tuple[float, float, float, float]) -> list:
    """MaxRects: what is left of a free rectangle around a used one (up to four maximal rectangles)."""
    fx, fy, fw, fh = free
    ux, uy, uw, uh = used
    if ux >= fx + fw - EPS or ux + uw <= fx + EPS or uy >= fy + fh - EPS or uy + uh <= fy + EPS:
        return [free]
    pieces = []
    if ux > fx + EPS:
        pieces.append((fx, fy, ux - fx, fh))
    if ux + uw < fx + fw - EPS:
        pieces.append((ux + uw, fy, fx + fw - ux - uw, fh))
    if uy > fy + EPS:
        pieces.append((fx, fy, fw, uy - fy))
    if uy + uh < fy + fh - EPS:
        pieces.append((fx, uy + uh, fw, fy + fh - uy - uh))
    return pieces


def _inside(inner: tuple, outer: tuple) -> bool:
    return (outer[0] - EPS <= inner[0] and outer[1] - EPS <= inner[1]
            and inner[0] + inner[2] <= outer[0] + outer[2] + EPS and inner[1] + inner[3] <= outer[1] + outer[3] + EPS)


def _cut(free: list, used: tuple) -> list:
    """MaxRects: the free rectangles after placing ``used``. Rectangles the part does not touch stay as they are and
    are never inside one another; only the new pieces are checked (dropped when inside another rectangle)."""
    untouched, pieces = [], []
    for rect in free:
        split = _split(rect, used)
        if split == [rect]:
            untouched.append(rect)
        else:
            pieces += [r for r in split if r[2] > EPS and r[3] > EPS]
    kept = []
    for i, rect in enumerate(pieces):
        if any(_inside(rect, other) for other in untouched):
            continue
        if any(j != i and _inside(rect, other) and (other != rect or j < i) for j, other in enumerate(pieces)):
            continue
        kept.append(rect)
    return untouched + kept


def _score(rule: str, free: tuple, size_x: float, size_y: float) -> tuple:
    fx, fy, fw, fh = free
    short, long = sorted((fw - size_x, fh - size_y))
    if rule == "area":
        return (fw * fh - size_x * size_y, short)
    if rule == "bottom_left":
        return (fy + size_y, fx)
    return (short, long)


def _free_plan(pieces: list[Piece], usable: tuple[float, float], trim: float, gap: float, rule: str,
               new_layout: Callable[[], SheetLayout], holes_of: HolesOf) -> tuple[list[SheetLayout], dict]:
    """One MaxRects plan of ``pieces`` (in this order); (layouts, part-in-part keys)."""
    layouts: list[SheetLayout] = []
    inner: dict[str, str] = {}
    hosts: dict[int, list] = {}            # layout index → [(free rect inside a hole, host key)]
    for piece in pieces:
        best = None
        for index, layout in enumerate(layouts):
            for free in layout._free:
                for size_x, size_y, rotated in _orientations(piece):
                    if size_x + gap <= free[2] + EPS and size_y + gap <= free[3] + EPS:
                        score = _score(rule, free, size_x + gap, size_y + gap)
                        if best is None or (score, index) < best[0]:
                            best = ((score, index), index, free, size_x, size_y, rotated)
        if best is None:
            layout = new_layout()
            layout._free = [(trim, trim, usable[0] + gap, usable[1] + gap)]
            layouts.append(layout)
            fitting = [(sx, sy, r) for sx, sy, r in _orientations(piece)
                       if sx + gap <= usable[0] + gap + EPS and sy + gap <= usable[1] + gap + EPS]
            size_x, size_y, rotated = min(fitting, key=lambda o: _score(rule, layout._free[0], o[0] + gap, o[1] + gap))
            best = (None, len(layouts) - 1, layout._free[0], size_x, size_y, rotated)
        _, index, free, size_x, size_y, rotated = best
        layout = layouts[index]
        x, y = free[0], free[1]
        layout.placements.append(Placement(piece.label, x, y, size_x, size_y, rotated, piece.key))
        for host_free, host in hosts.get(index, []):
            if host_free[0] - EPS <= x and host_free[1] - EPS <= y and x + size_x + gap <= host_free[0] + host_free[2] \
                    + EPS and y + size_y + gap <= host_free[1] + host_free[3] + EPS:
                inner[piece.key] = host
                break
        layout._free = _cut(layout._free, (x, y, size_x + gap, size_y + gap))
        for hx0, hy0, hx1, hy1 in holes_of(piece.key, x, y, size_x, size_y, rotated):
            room = (hx0 + gap, hy0 + gap, hx1 - hx0 - gap, hy1 - hy0 - gap)
            if room[2] > EPS and room[3] > EPS:
                layout._free.append(room)
                hosts.setdefault(index, []).append((room, piece.key))
    return layouts, inner


def layout_problems(layout: SheetLayout, gap: float, holes_of: HolesOf = _no_holes) -> list[str]:
    """E++: what is wrong with a layout geometrically (empty = every part on the trimmed sheet, apart)."""
    problems = []
    low_x, low_y = layout.trim - EPS * 10, layout.trim - EPS * 10
    high_x, high_y = layout.sheet_length - layout.trim + 1e-4, layout.sheet_width - layout.trim + 1e-4
    rects = [(p, (p.x, p.y, p.x + p.size_x, p.y + p.size_y)) for p in layout.placements]
    holes = {p.key or p.label: holes_of(p.key, p.x, p.y, p.size_x, p.size_y, p.rotated) for p, _ in rects}
    for p, (x0, y0, x1, y1) in rects:
        if x0 < low_x or y0 < low_y or x1 > high_x or y1 > high_y:
            problems.append(f"{p.key or p.label} leaves the trimmed sheet")
    for i, (a, ra) in enumerate(rects):
        for b, rb in rects[i + 1:]:
            apart = max(rb[0] - ra[2], ra[0] - rb[2], rb[1] - ra[3], ra[1] - rb[3])
            if apart >= gap - 1e-4:
                continue
            nested = False
            for host, guest, rect in ((a, b, rb), (b, a, ra)):
                for hx0, hy0, hx1, hy1 in holes.get(host.key or host.label, []):
                    if rect[0] >= hx0 + gap - 1e-4 and rect[1] >= hy0 + gap - 1e-4 and rect[2] <= hx1 - gap + 1e-4 \
                            and rect[3] <= hy1 - gap + 1e-4:
                        nested = True
            if not nested:
                problems.append(f"{a.key or a.label} and {b.key or b.label} are {apart:.2f} mm apart (gap {gap:g})")
    return problems


def _stock_of(stock: Iterable, material: str, thickness: float) -> list:
    """The stock pieces of one board, in the order they are opened: offcuts, then whole sheets, smallest first."""
    key = _key(material, thickness)
    found = [item for item in stock if _key(item.material, item.thickness) == key]
    return sorted(found, key=lambda item: (item.kind != "offcut", item.length * item.width, item.code))


def _opened(item, catalog: Catalog, material: str, thickness: float, price: float,
            offcut_trim: float = 0.0) -> SheetLayout:
    trim = offcut_trim if item.kind == "offcut" else catalog.trim
    return SheetLayout(material, thickness, item.length, item.width, trim, catalog.kerf, price,
                       _free=[(trim, trim, item.length - 2 * trim, item.width - 2 * trim)], stock_code=item.code,
                       offcut=item.kind == "offcut")


def _fits(piece: Piece, length: float, width: float) -> bool:
    return any(sx <= length + EPS and sy <= width + EPS for sx, sy, _ in _orientations(piece))


def offcuts(layout: SheetLayout, min_length: float = MIN_OFFCUT_LENGTH,
            min_width: float = MIN_OFFCUT_WIDTH) -> list[tuple]:
    """The rests of a layout worth keeping, (x, y, length, width): the largest free rectangle first (a kerf away from
    every part and every other offcut), then the next, while one is at least ``min_length`` × ``min_width`` (either
    way round). Whole millimetres, never larger than the free room. November 2026: once per sheet and parts on it
    (the saw plan is tried many ways, and many of them lay a sheet out alike)."""
    return list(_offcuts(layout.trim, layout.kerf, layout.sheet_length, layout.sheet_width,
                         tuple((p.x, p.y, p.size_x, p.size_y) for p in layout.placements), min_length, min_width))


@lru_cache(maxsize=2048)
def _offcuts(trim: float, kerf: float, sheet_length: float, sheet_width: float, placed: tuple, min_length: float,
             min_width: float) -> tuple:
    free = [(trim, trim, sheet_length - 2 * trim, sheet_width - 2 * trim)]
    for x, y, size_x, size_y in placed:
        free = _cut(free, (x - kerf, y - kerf, size_x + 2 * kerf, size_y + 2 * kerf))
    found = []
    while True:
        rects = [(math.ceil(x), math.ceil(y), math.floor(x + w) - math.ceil(x), math.floor(y + h) - math.ceil(y))
                 for x, y, w, h in free]
        keep = [r for r in rects if max(r[2], r[3]) >= min_length - 1e-6 and min(r[2], r[3]) >= min_width - 1e-6]
        if not keep:
            return tuple(found)
        best = max(keep, key=lambda r: (r[2] * r[3], r[2]))
        found.append(tuple(float(v) for v in best))
        free = _cut(free, (best[0] - kerf, best[1] - kerf, best[2] + 2 * kerf, best[3] + 2 * kerf))


@dataclass(frozen=True)
class Summary:
    """The parts, the offcuts worth keeping and the waste of some sheets (m²); the largest offcut (mm)."""
    sheets: int
    area: float
    parts: float
    offcuts: float
    offcut_count: int
    largest: tuple = (0.0, 0.0)

    @property
    def waste(self) -> float:
        return max(0.0, self.area - self.parts - self.offcuts)

    @property
    def waste_share(self) -> float:
        return self.waste / self.area if self.area else 0.0

    @property
    def largest_area(self) -> float:
        return self.largest[0] * self.largest[1] / 1e6


def summary(layouts: Iterable[SheetLayout], min_length: float = MIN_OFFCUT_LENGTH,
            min_width: float = MIN_OFFCUT_WIDTH) -> Summary:
    layouts = list(layouts)
    rests = [rect for layout in layouts for rect in offcuts(layout, min_length, min_width)]
    largest = max(rests, key=lambda r: r[2] * r[3], default=(0.0, 0.0, 0.0, 0.0))
    return Summary(len(layouts), sum(l.sheet_length * l.sheet_width for l in layouts) / 1e6,
                   sum(l.used_area for l in layouts) / 1e6, sum(r[2] * r[3] for r in rests) / 1e6, len(rests),
                   (max(largest[2], largest[3]), min(largest[2], largest[3])))


def summaries(result: "NestingResult") -> dict[tuple[str, float], Summary]:
    """``summary`` of every board (material, thickness) of a plan."""
    groups: dict[tuple[str, float], list[SheetLayout]] = {}
    for layout in result.layouts:
        groups.setdefault((layout.material, layout.thickness), []).append(layout)
    return {key: summary(layouts) for key, layouts in groups.items()}


# The ways the saw plan is tried; the first of each is today's single plan (November 2026).
SAW_ORDERS = (lambda p: (max(p.length, p.width), p.length * p.width), lambda p: (p.length * p.width, max(p.length, p.width)),
              lambda p: (p.length + p.width, p.length * p.width), lambda p: (min(p.length, p.width), max(p.length, p.width)))
_GROUP_PLANS: dict = {}    # November 2026: a board's saw plan by its pieces and sheet (``nest``), the last few
SAW_SCORES = ("short", "long", "area")
SAW_SPLITS = ("shorter", "longer", "area")
SAW_PICKS = ("first", "fullest")


def _saw_plan(pieces: list[Piece], catalog: Catalog, material: str, thickness: float, stock: list, order, score: str,
              split: str, pick: str, offcut_trim: float = 0.0) -> tuple[list[SheetLayout], list[str]]:
    """One saw plan of a board's pieces: (layouts, the pieces too big for a sheet)."""
    sheet = catalog.sheet_for(material, thickness)
    usable = (sheet.length - 2 * catalog.trim, sheet.width - 2 * catalog.trim)
    waiting = list(stock)
    own: list[SheetLayout] = []
    oversized: list[str] = []
    for piece in sorted(pieces, key=order, reverse=True):
        targets = own if pick == "first" else sorted(own, key=lambda layout: -layout.utilization)
        if any(_place(layout, piece, score, split) for layout in targets):
            continue
        item = next((item for item in waiting if _fits(piece, *_opened(item, catalog, material, thickness, 0.0,
                                                                         offcut_trim)._free[0][2:])), None)
        if item is not None:
            waiting.remove(item)
            layout = _opened(item, catalog, material, thickness, sheet.price, offcut_trim)
        elif _fits(piece, *usable):
            layout = SheetLayout(material, thickness, sheet.length, sheet.width, catalog.trim, catalog.kerf,
                                 sheet.price, _free=[(catalog.trim, catalog.trim, *usable)])
        else:
            oversized.append(f"{piece.label} {i18n.number(piece.length)}×{i18n.number(piece.width)} "
                             f"({material_label(material)} {i18n.number(thickness)} mm)")
            continue
        _place(layout, piece, score, split)
        own.append(layout)
    return own, oversized


def _plan_key(layouts: list[SheetLayout], goal: str) -> tuple:
    """Smaller is better: the fewest sheets to buy, then the goal (rounded, so a near tie keeps the earlier plan)."""
    bought = sum(1 for layout in layouts if not layout.stock_code)
    found = summary(layouts)
    if goal == "offcut":
        return (bought, len(layouts), -round(found.largest_area, 2), -round(found.offcuts, 2), found.offcut_count)
    return (bought, len(layouts), round(found.waste, 2), found.offcut_count)


def nest(rows: Iterable[CutlistRow], catalog: Catalog, method: str = "guillotine",
         holes_of: HolesOf | None = None, stock: Iterable = (), goal: str | None = None,
         offcut_trim: float = 0.0) -> NestingResult:
    """The sheets of ``rows``: guillotine cuts (the saw plan), or E++ ``"free"`` (router: see the docstring);
    ``stock``: the workshop's pieces, used before new sheets (see the docstring); ``goal``: "waste" or "offcut" (the
    catalogue's ``nest_goal`` when not given)."""
    stock = list(stock)
    goal = goal or getattr(catalog, "nest_goal", "waste")
    if goal not in GOALS:
        goal = "waste"
    rows = list(rows)
    if any(catalog.sheet_for(row.material, row.thickness).others for row in rows):
        return _nest_sizes(rows, catalog, method, holes_of, stock, goal, offcut_trim)
    if method == "free" and not stock:
        return _nest_free(rows, catalog, holes_of or _no_holes)
    # Spellings of one board ("Suntalam", "suntalam ") share its sheets; the first spelling is shown.
    groups: dict[tuple[str, float], list[Piece]] = {}
    shown: dict[tuple[str, float], tuple[str, float]] = {}
    for row in rows:
        sheet = catalog.sheet_for(row.material, row.thickness)
        rotate = not sheet.grain or not row.grain
        ids = [bit.strip() for bit in row.part_id.split(",") if bit.strip()]
        group = shown.setdefault(_key(row.material, row.thickness), (row.material, row.thickness))
        for index in range(row.quantity):
            key = ids[index] if len(ids) == row.quantity else ""
            groups.setdefault(group, []).append(
                Piece(row.part_name, row.cut_length, row.cut_width, rotate, row.grain, key))
    layouts: list[SheetLayout] = []
    oversized: list[str] = []
    for (material, thickness), pieces in groups.items():
        waiting = _stock_of(stock, material, thickness)
        # November 2026: a board's plan is kept by its pieces (without stock): after a change of the model only the
        # boards whose pieces changed are planned again (a copy goes out: a layout is filled in place).
        sheet = catalog.sheet_for(material, thickness)
        kept = None if waiting else (material, thickness, tuple(pieces), goal, sheet.length, sheet.width, sheet.price,
                                     sheet.known, catalog.trim, catalog.kerf, i18n.language())
        if kept is not None and kept in _GROUP_PLANS:
            own, too_big = deepcopy(_GROUP_PLANS[kept])
            layouts.extend(own)
            oversized.extend(too_big)
            continue
        best = None
        tried = set()
        for number, (order, score, split, pick) in enumerate(product(SAW_ORDERS, SAW_SCORES, SAW_SPLITS, SAW_PICKS)):
            # November 2026: two orders that sort the pieces alike make the same plan; the later one (a larger
            # number) never wins a tie, so it is not made again.
            sequence = (tuple(sorted(pieces, key=order, reverse=True)), score, split, pick)
            if sequence in tried:
                continue
            tried.add(sequence)
            own, too_big = _saw_plan(pieces, catalog, material, thickness, waiting, order, score, split, pick,
                                     offcut_trim)
            # November 2026: a plan with more sheets to buy, or more sheets, never wins: its offcuts are not looked at.
            if best is not None and (sum(1 for layout in own if not layout.stock_code), len(own)) > best[0][:2]:
                continue
            key = (*_plan_key(own, goal), number)
            if best is None or key < best[0]:
                best = (key, own, too_big)
        if kept is not None:
            if len(_GROUP_PLANS) >= 64:
                del _GROUP_PLANS[next(iter(_GROUP_PLANS))]
            _GROUP_PLANS[kept] = deepcopy((best[1], best[2]))
        layouts.extend(best[1])
        oversized.extend(best[2])
    return NestingResult(layouts, oversized, "free" if method == "free" else "guillotine")


def _nest_sizes(rows: list[CutlistRow], catalog: Catalog, method: str, holes_of: HolesOf | None, stock: list,
                goal: str, offcut_trim: float) -> NestingResult:
    """``nest`` board by board, a board bought in several sizes on the sizes that cost least."""
    groups: dict[tuple, list[CutlistRow]] = {}
    for row in rows:
        groups.setdefault(_key(row.material, row.thickness), []).append(row)
    found = NestingResult([], [], "free" if method == "free" else "guillotine")
    for group in groups.values():
        sheet = catalog.sheet_for(group[0].material, group[0].thickness)
        if sheet.others:
            result = _best_sizes(group, sheet, catalog, method, holes_of, stock, goal, offcut_trim)
        else:
            result = nest(group, catalog, method, holes_of, stock, goal, offcut_trim)
        found.layouts += result.layouts
        found.oversized += result.oversized
        found.inner.update(result.inner)
    return found


def _best_sizes(rows: list[CutlistRow], sheet, catalog: Catalog, method: str, holes_of: HolesOf | None, stock: list,
                goal: str, offcut_trim: float) -> NestingResult:
    singles: dict[str, CutlistRow] = {}             # each part on its own, by its ID: a sheet planned again
    for row in rows:
        ids = [bit.strip() for bit in row.part_id.split(",") if bit.strip()]
        if len(ids) == row.quantity:
            singles.update({key: replace(row, quantity=1, part_id=key) for key in ids})
    priced = all(price > 0 for _, _, price in sheet.sizes)

    def cost(length: float, width: float, price: float) -> float:
        return price if priced else length * width

    sizes = sorted(sheet.sizes, key=lambda size: cost(*size))
    catalogs = {size: catalog.with_sheet(sheet.in_size(*size)) for size in sizes}
    best = None
    for size in sizes:
        result = nest(rows, catalogs[size], method, holes_of, stock, goal, offcut_trim)
        moved: dict[tuple, list[SheetLayout]] = {}
        for index, layout in enumerate(result.layouts):
            keys = [p.key for p in layout.placements]
            if layout.stock_code or not all(key in singles for key in keys):
                continue
            for smaller in sizes[:sizes.index(size)]:
                again = nest([singles[key] for key in keys], catalogs[smaller], method, holes_of, (), goal)
                if len(again.layouts) == 1 and not again.oversized:
                    result.layouts[index] = again.layouts[0]
                    result.inner = {k: v for k, v in result.inner.items() if k not in keys} | again.inner
                    moved.setdefault(smaller, []).append(again.layouts[0])
                    break
        for smaller, group in moved.items():            # half-empty sheets of one size: their parts together
            keys = [p.key for layout in group for p in layout.placements]
            again = nest([singles[key] for key in keys], catalogs[smaller], method, holes_of, (), goal)
            if len(group) > len(again.layouts) and not again.oversized:
                result.layouts = [l for l in result.layouts if not any(l is g for g in group)] + again.layouts
                result.inner = {k: v for k, v in result.inner.items() if k not in keys} | again.inner
        bought = [layout for layout in result.layouts if not layout.stock_code]
        key = (len(result.oversized), round(sum(cost(l.sheet_length, l.sheet_width, l.price) for l in bought), 2),
               len(bought))
        if best is None or key < best[0]:
            best = (key, result)
    return best[1]


def _groups(rows: Iterable[CutlistRow], catalog: Catalog) -> dict[tuple[str, float], list[Piece]]:
    groups: dict[tuple[str, float], list[Piece]] = {}
    shown: dict[tuple[str, float], tuple[str, float]] = {}
    for row in rows:
        sheet = catalog.sheet_for(row.material, row.thickness)
        rotate = not sheet.grain or not row.grain
        ids = [bit.strip() for bit in row.part_id.split(",") if bit.strip()]
        group = shown.setdefault(_key(row.material, row.thickness), (row.material, row.thickness))
        for index in range(row.quantity):
            key = ids[index] if len(ids) == row.quantity else ""
            groups.setdefault(group, []).append(
                Piece(row.part_name, row.cut_length, row.cut_width, rotate, row.grain, key))
    return groups


def _extent(layouts: list[SheetLayout]) -> float:
    """How far along the sheets the parts reach, summed: smaller leaves longer offcuts at the sheet ends."""
    return round(sum(max((p.x + p.size_x for p in layout.placements), default=0.0) for layout in layouts), 3)


SORTS = (lambda p: (p.length * p.width, max(p.length, p.width)), lambda p: (max(p.length, p.width), p.length * p.width),
         lambda p: (p.length + p.width, p.length * p.width))
RULES = ("short_side", "area", "bottom_left")


def _nest_free(rows: list, catalog: Catalog, holes_of: HolesOf) -> NestingResult:
    rows = list(rows)
    guillotine = nest(rows, catalog)
    layouts: list[SheetLayout] = []
    oversized: list[str] = []
    inner: dict[str, str] = {}
    for (material, thickness), pieces in _groups(rows, catalog).items():
        sheet = catalog.sheet_for(material, thickness)
        usable = (sheet.length - 2 * catalog.trim, sheet.width - 2 * catalog.trim)
        fitting = []
        for piece in pieces:
            if any(sx <= usable[0] + EPS and sy <= usable[1] + EPS for sx, sy, _ in _orientations(piece)):
                fitting.append(piece)
            else:
                oversized.append(f"{piece.label} {i18n.number(piece.length)}×{i18n.number(piece.width)} "
                                 f"({material_label(material)} {i18n.number(thickness)} mm)")

        def new_layout() -> SheetLayout:
            return SheetLayout(material, thickness, sheet.length, sheet.width, catalog.trim, catalog.kerf, sheet.price)
        keys = {piece.key for piece in fitting}
        saw = [layout for layout in guillotine.layouts if layout.material == material
               and layout.thickness == thickness and {p.key for p in layout.placements} <= keys]
        candidates = [(len(saw), _extent(saw), -1, saw, {})] if saw else []
        for number, (order, rule) in enumerate((o, r) for o in SORTS for r in RULES):
            ordered = sorted(fitting, key=order, reverse=True)
            plan, nested = _free_plan(ordered, usable, catalog.trim, catalog.kerf, rule, new_layout, holes_of)
            candidates.append((len(plan), _extent(plan), number, plan, nested))
        _, _, _, best, nested = min(candidates, key=lambda c: c[:3])
        for layout in best:
            layout._free = []
        layouts.extend(best)
        inner.update(nested)
    return NestingResult(layouts, oversized, "free", inner)
