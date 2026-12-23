"""The workshop's board stock (October 2026): every sheet and offcut on the rack with its own code; pure Python.

A whole sheet is entered with its material, thickness and size (several at once get one code each); the saw plan of a
project (``plan``) cuts from the stock first, the offcuts before whole sheets, and buys new sheets only for what is
left. When the job is cut, ``record`` takes the pieces it used out of the stock and puts the offcuts it leaves
(``offcuts``: free rectangles of the plan at least ``min_length`` × ``min_width``) back in, each with a new code whose
``source`` is the piece it came from, so "the offcut of ST000012" is found again. What is left of a sheet that is
neither a part nor an offcut is waste (``Waste``). Every change is written to the history (``Movement``).

Codes are ``ST`` and six digits (Code 128 on the label, typed or read by a barcode scanner: ``find``). The stock is
one file in the workshop's data folder (``stock.json``), written atomically with the previous one kept as ``.bak``.
"""
from dataclasses import dataclass, field, replace
from datetime import date
import json
import math
from pathlib import Path
from typing import Any, Iterable

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.materials import Catalog, _key
from mobilya.services.nesting import MIN_OFFCUT_LENGTH, MIN_OFFCUT_WIDTH, NestingResult, offcuts, nest

__all__ = ["FILE_NAME", "Group", "Movement", "Offcut", "OnRack", "Stock", "StockItem", "StockPlan", "add_offcut",
           "add_sheets", "back", "delete", "edit", "find", "groups", "labels", "load", "matching", "offcuts", "on_rack",
           "plan", "record", "save", "scrap"]

FILE_NAME = "stock.json"
FORMAT = "mobilya-stock"
PREFIX = "ST"
KINDS = ("sheet", "offcut")
STATES = ("in", "used", "scrapped")
ACTIONS = ("in", "cut", "offcut", "scrap", "back", "edit", "delete")
MIN_LENGTH, MIN_WIDTH = MIN_OFFCUT_LENGTH, MIN_OFFCUT_WIDTH      # mm: a smaller rest of a sheet is waste


def _today(today: str | None) -> str:
    return today or date.today().isoformat()


def _size(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(tr("{what} must be a positive number of millimetres.", what=what))
    return round(float(value), 1)


# ------------------------------------------------------------------------------------------------ data
@dataclass(frozen=True)
class StockItem:
    """One piece on the rack: a whole sheet or an offcut, with its own code."""
    code: str
    kind: str                       # sheet | offcut
    material: str
    thickness: float
    length: float                   # along the grain (the sheet's length)
    width: float
    status: str = "in"              # in | used | scrapped
    source: str = ""                # an offcut: the code of the piece it was cut from ("": a sheet bought for the job)
    job: str = ""                   # the job it was used in (used) or left over from (an offcut)
    added: str = ""                 # ISO dates
    used: str = ""
    place: str = ""                 # where it stands in the workshop ("Rack A")
    note: str = ""

    def __post_init__(self) -> None:
        if self.kind not in KINDS or self.status not in STATES:
            raise ValueError(tr("Stock: {code} has an unknown kind or state.", code=self.code))
        if not str(self.material).strip():
            raise ValueError(tr("Stock: {code} needs a material.", code=self.code))
        for value, what in ((self.thickness, tr("The thickness")), (self.length, tr("The length")),
                            (self.width, tr("The width"))):
            _size(value, what)

    @property
    def area(self) -> float:
        """m²."""
        return self.length * self.width / 1e6

    def to_json(self) -> dict:
        return {name: getattr(self, name) for name in self.__dataclass_fields__}

    @classmethod
    def from_json(cls, data: dict) -> "StockItem":
        known = {name: data[name] for name in cls.__dataclass_fields__ if name in data}
        return cls(**known)


@dataclass(frozen=True)
class Movement:
    """One line of the history: what happened to a piece, when and in which job."""
    day: str
    code: str
    action: str                     # in | cut | offcut | scrap | back | edit | delete
    job: str = ""
    note: str = ""

    def to_json(self) -> list:
        return [self.day, self.code, self.action, self.job, self.note]

    @classmethod
    def from_json(cls, data: list) -> "Movement":
        return cls(*[str(value) for value in data[:5]])


@dataclass(frozen=True)
class Stock:
    items: tuple[StockItem, ...] = ()
    log: tuple[Movement, ...] = ()
    serial: int = 0                 # the last code given
    min_length: float = MIN_LENGTH  # a rest of a sheet at least this long and this wide is an offcut
    min_width: float = MIN_WIDTH

    def item(self, code: str) -> StockItem | None:
        return next((item for item in self.items if item.code == code), None)

    def on_rack(self) -> list[StockItem]:
        return [item for item in self.items if item.status == "in"]

    def history(self, code: str) -> list[Movement]:
        return [line for line in self.log if line.code == code]

    def children(self, code: str) -> list[StockItem]:
        """The offcuts cut from this piece."""
        return [item for item in self.items if item.source == code]

    def to_json(self) -> dict:
        return {"format": FORMAT, "version": 1, "serial": self.serial, "min_length": self.min_length,
                "min_width": self.min_width, "items": [item.to_json() for item in self.items],
                "log": [line.to_json() for line in self.log]}

    @classmethod
    def from_json(cls, data: dict) -> "Stock":
        if data.get("format") != FORMAT:
            raise ValueError(tr("This is not a Freeniture stock file."))
        items = tuple(StockItem.from_json(item) for item in data.get("items", []))
        if len({item.code for item in items}) != len(items):
            raise ValueError(tr("The stock file has a code twice."))
        return cls(items, tuple(Movement.from_json(line) for line in data.get("log", [])), int(data.get("serial", 0)),
                   _size(data.get("min_length", MIN_LENGTH), tr("The length")),
                   _size(data.get("min_width", MIN_WIDTH), tr("The width")))


# ------------------------------------------------------------------------------------------------ store
def stock_path(data_dir: Path) -> Path:
    return Path(data_dir) / FILE_NAME


def load(data_dir: Path) -> Stock:
    """The workshop's stock (empty when there is no file). An unreadable file raises and is never replaced."""
    path = stock_path(data_dir)
    if not path.is_file():
        return Stock()
    try:
        return Stock.from_json(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The stock file could not be read and is left as it is: {path} ({problem})",
                                path=str(path), problem=str(exc)[:200])) from exc


def save(data_dir: Path, stock: Stock) -> None:
    """Atomically, the previous file kept as ``stock.json.bak``."""
    path = stock_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(stock.to_json(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                         newline="\n")
    if path.is_file():
        path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
    temporary.replace(path)


# ------------------------------------------------------------------------------------------------ changes
def _next(stock: Stock, count: int) -> tuple[Stock, list[str]]:
    codes = [f"{PREFIX}{stock.serial + i:06d}" for i in range(1, count + 1)]
    return replace(stock, serial=stock.serial + count), codes


def _logged(stock: Stock, lines: Iterable[Movement]) -> Stock:
    return replace(stock, log=stock.log + tuple(lines))


def add_sheets(stock: Stock, material: str, thickness: float, length: float, width: float, count: int = 1,
               place: str = "", note: str = "", today: str | None = None) -> tuple[Stock, list[str]]:
    """``count`` whole sheets, each with its own code."""
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 500:
        raise ValueError(tr("Enter 1 to 500 sheets at a time."))
    day = _today(today)
    stock, codes = _next(stock, count)
    items = [StockItem(code, "sheet", str(material).strip(), _size(thickness, tr("The thickness")),
                       _size(length, tr("The length")), _size(width, tr("The width")), added=day, place=place.strip(),
                       note=note.strip()) for code in codes]
    stock = replace(stock, items=stock.items + tuple(items))
    return _logged(stock, [Movement(day, code, "in", note=note.strip()) for code in codes]), codes


def add_offcut(stock: Stock, material: str, thickness: float, length: float, width: float, source: str = "",
               job: str = "", place: str = "", note: str = "", today: str | None = None) -> tuple[Stock, str]:
    """One offcut (entered by hand, or left by a cut: ``source`` the piece it came from)."""
    day = _today(today)
    stock, (code,) = _next(stock, 1)
    item = StockItem(code, "offcut", str(material).strip(), _size(thickness, tr("The thickness")),
                     _size(length, tr("The length")), _size(width, tr("The width")), source=source, job=job,
                     added=day, place=place.strip(), note=note.strip())
    stock = replace(stock, items=stock.items + (item,))
    return _logged(stock, [Movement(day, code, "offcut" if source or job else "in", job, note.strip())]), code


def _known(stock: Stock, codes: Iterable[str]) -> list[str]:
    codes = list(dict.fromkeys(codes))
    missing = [code for code in codes if stock.item(code) is None]
    if missing:
        raise ValueError(tr("{code} is not in the stock.", code=missing[0]))
    return codes


def _with(stock: Stock, changed: dict[str, StockItem]) -> Stock:
    return replace(stock, items=tuple(changed.get(item.code, item) for item in stock.items))


def edit(stock: Stock, code: str, today: str | None = None, **changes: Any) -> Stock:
    """Material, thickness, size, place or note of one piece (a wrong entry put right)."""
    (code,) = _known(stock, [code])
    allowed = {"material", "thickness", "length", "width", "place", "note"}
    if set(changes) - allowed:
        raise ValueError(tr("Only the material, thickness, size, place and note of a piece can be changed."))
    item = stock.item(code)
    new = replace(item, **{key: (str(value).strip() if key in ("material", "place", "note") else value)
                           for key, value in changes.items()})
    if new == item:
        return stock
    said = ", ".join(f"{key}={getattr(new, key)}" for key in changes if getattr(new, key) != getattr(item, key))
    return _logged(_with(stock, {code: new}), [Movement(_today(today), code, "edit", note=said)])


def scrap(stock: Stock, codes: Iterable[str], note: str = "", today: str | None = None) -> Stock:
    """Pieces thrown away or damaged: out of the stock, kept in the history."""
    day = _today(today)
    codes = _known(stock, codes)
    changed = {code: replace(stock.item(code), status="scrapped", used=day) for code in codes}
    return _logged(_with(stock, changed), [Movement(day, code, "scrap", note=note.strip()) for code in codes])


def back(stock: Stock, codes: Iterable[str], today: str | None = None) -> Stock:
    """Pieces taken out by mistake (used or scrapped) back on the rack."""
    day = _today(today)
    codes = _known(stock, codes)
    changed = {code: replace(stock.item(code), status="in", used="", job=stock.item(code).job
                             if stock.item(code).kind == "offcut" else "") for code in codes}
    return _logged(_with(stock, changed), [Movement(day, code, "back") for code in codes])


def delete(stock: Stock, codes: Iterable[str], today: str | None = None) -> Stock:
    """Entries made by mistake: gone from the list (the history says so)."""
    day = _today(today)
    codes = set(_known(stock, codes))
    kept = tuple(item for item in stock.items if item.code not in codes)
    return _logged(replace(stock, items=kept), [Movement(day, code, "delete") for code in sorted(codes)])


def find(stock: Stock, text: str) -> StockItem | None:
    """The piece of a typed or scanned code ("st12", "ST000012", a label's QR text "ST000012;…")."""
    text = str(text).strip().split(";")[0].strip().upper()
    if not text:
        return None
    if text.startswith(PREFIX) and text[len(PREFIX):].isdigit():
        text = f"{PREFIX}{int(text[len(PREFIX):]):06d}"
    elif text.isdigit():
        text = f"{PREFIX}{int(text):06d}"
    return stock.item(text)


# ------------------------------------------------------------------------------------------------ the plan
@dataclass(frozen=True)
class Offcut:
    """A rest of a sheet in the plan big enough to keep: its place on the layout (x along the sheet's length)."""
    layout: int                     # index in the plan's layouts
    x: float
    y: float
    length: float
    width: float


@dataclass(frozen=True)
class Waste:
    """Per layout: what is cut into parts, kept as offcuts and thrown away (m²)."""
    layout: int
    parts: float
    offcuts: float
    waste: float


@dataclass
class StockPlan:
    nesting: NestingResult
    used: list[str] = field(default_factory=list)            # stock codes cut
    offcuts: list[Offcut] = field(default_factory=list)
    waste: list[Waste] = field(default_factory=list)

    def to_buy(self) -> dict[tuple[str, float], int]:
        return self.nesting.to_buy()

    def offcuts_of(self, index: int) -> list[Offcut]:
        return [offcut for offcut in self.offcuts if offcut.layout == index]


def plan(rows: Iterable, catalog: Catalog, stock: Stock, method: str = "guillotine",
         offcut_trim: float = 0.0) -> StockPlan:
    """The saw plan of the cut list cut from the stock first (``nesting.nest`` with the pieces on the rack), the
    offcuts it leaves and its waste."""
    result = nest(rows, catalog, method, stock=stock.on_rack(), offcut_trim=offcut_trim)
    found = StockPlan(result, [layout.stock_code for layout in result.layouts if layout.stock_code])
    for index, layout in enumerate(result.layouts):
        rests = [Offcut(index, *rect) for rect in offcuts(layout, stock.min_length, stock.min_width)]
        found.offcuts += rests
        parts = layout.used_area / 1e6
        kept = sum(r.length * r.width for r in rests) / 1e6
        found.waste.append(Waste(index, round(parts, 3), round(kept, 3),
                                 round(max(0.0, layout.sheet_length * layout.sheet_width / 1e6 - parts - kept), 3)))
    return found


def record(stock: Stock, cut: StockPlan, job: str, today: str | None = None,
           keep: Iterable[int] | None = None) -> tuple[Stock, list[str]]:
    """The job is cut: the stock pieces of the plan leave the rack (used in ``job``), its offcuts (``keep``: their
    indexes in ``cut.offcuts``, all by default) come in with new codes. Returns the stock and the new codes."""
    day = _today(today)
    on_rack = {item.code for item in stock.on_rack()}
    gone = [code for code in cut.used if code not in on_rack]
    if gone:
        raise ValueError(tr("{code} is no longer in the stock; make the plan again.", code=gone[0]))
    changed = {code: replace(stock.item(code), status="used", used=day, job=job) for code in cut.used}
    stock = _logged(_with(stock, changed), [Movement(day, code, "cut", job) for code in cut.used])
    keep = set(range(len(cut.offcuts)) if keep is None else keep)
    codes = []
    for index, rest in enumerate(cut.offcuts):
        if index not in keep:
            continue
        layout = cut.nesting.layouts[rest.layout]
        stock, code = add_offcut(stock, layout.material, layout.thickness, rest.length, rest.width,
                                 source=layout.stock_code, job=job, today=day,
                                 note="" if layout.stock_code else tr("from a new sheet"))
        codes.append(code)
    return stock, codes


def matching(stock: Stock, material: str, thickness: float) -> list[StockItem]:
    """The pieces on the rack of one board (spellings like the plan's)."""
    key = _key(material, thickness)
    return [item for item in stock.on_rack() if _key(item.material, item.thickness) == key]


def labels(items: Iterable[StockItem]) -> list:
    """One label per piece (``services.labels.Label``): its code as the barcode and the QR text, the kind, the size,
    the material, where it came from and where it stands."""
    from mobilya.services.labels import Label
    found = []
    for item in items:
        bits = [tr("from {code}", code=item.source)] if item.source else []
        if item.job:
            bits.append(item.job)
        found.append(Label(item.code, tr("Offcut") if item.kind == "offcut" else tr("Sheet"), item.place, "",
                           (item.length, item.width, item.thickness), item.material, grain="length",
                           note=" · ".join(bits)))
    return found


@dataclass(frozen=True)
class OnRack:
    """What the rack holds of one board: whole sheets, offcuts and their area (m²)."""
    sheets: int = 0
    offcuts: int = 0
    area: float = 0.0


def on_rack(stock: Stock, material: str, thickness: float) -> OnRack:
    items = matching(stock, material, thickness)
    return OnRack(sum(1 for item in items if item.kind == "sheet"), sum(1 for item in items if item.kind == "offcut"),
                  round(sum(item.area for item in items), 3))


@dataclass(frozen=True)
class Group:
    """Pieces alike (one material, thickness, size, kind and state) shown as one row with their count."""
    material: str
    thickness: float
    length: float
    width: float
    kind: str
    status: str
    codes: tuple[str, ...]
    places: tuple[str, ...]

    @property
    def count(self) -> int:
        return len(self.codes)

    @property
    def area(self) -> float:
        return self.count * self.length * self.width / 1e6


def groups(items: Iterable[StockItem]) -> list[Group]:
    """The pieces gathered by material (spellings alike), thickness, size, kind and state, in the order they come."""
    found: dict[tuple, list[StockItem]] = {}
    for item in items:
        key = (_key(item.material, item.thickness), item.length, item.width, item.kind, item.status)
        found.setdefault(key, []).append(item)
    return [Group(alike[0].material, alike[0].thickness, alike[0].length, alike[0].width, alike[0].kind,
                  alike[0].status, tuple(i.code for i in alike), tuple(dict.fromkeys(i.place for i in alike if i.place)))
            for alike in found.values()]
