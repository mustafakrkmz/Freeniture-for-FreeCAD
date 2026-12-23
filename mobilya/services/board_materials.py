"""The workshop's board materials (October 2026): a type (Suntalam, MDF Lam…) and a colour (Antrasit, Ceviz…).

A part, a stock piece and a catalogue sheet name their material by its name ("Suntalam Antrasit"); the library says
which type and which colour that name is, the colour it is drawn in (the 3D model, the swatches), the maker's decor
code and whether it has a grain. A name without an entry (typed on a part, or an old project) is still a material:
its type is the longest known type its name starts with ("Suntalam Beyaz Parlak" → Suntalam), else the name itself.
A material without a display colour keeps the part colours of the 3D model.

For the render (November 2026) a material may also carry a decor photo (``photo``: the maker's swatch, a file of the
data folder's ``decors``) and how much of the board one photo covers (``size``, mm): the most lifelike look there is.
Without a photo the render takes the colour (a wood's grain dyed to it), else the words of the name
(``domain.render``).

The shipped list (``materials.json`` → ``board_materials``) is the start; once the workshop saves its own list, that
list is used (like the edge bands). Pure Python.
"""
from dataclasses import dataclass, replace
import re
from typing import Any, Iterable

from mobilya.errors import FurnitureError
from mobilya.i18n import tr

__all__ = ["BOARD_TYPES", "BoardMaterial", "board_of", "checked", "default_name", "find", "names", "type_of", "types"]

COLOR = re.compile(r"#[0-9a-fA-F]{6}")
MAX_NAME = 120
# December 2026: the boards a workshop buys, in the order the stock shows them; a decor's own type is one of them (a
# matt, high-gloss or acrylic panel is a faced MDF), so a decor never makes a board type of its own.
BOARD_TYPES = ("Suntalam", "MDF Lam", "MDF", "MDF Lake", "Kontrplak", "HDF", "Laminat Tezgah")
_FACED = {"mat panel": "MDF Lam", "parlak panel": "MDF Lam", "akrilik panel": "MDF Lam"}


def board_of(kind: str) -> str:
    """The board a material type is: "Mat Panel" → "MDF Lam"; any other type itself."""
    return _FACED.get(" ".join(str(kind).split()).casefold(), kind)


def default_name(kind: str, colour: str) -> str:
    """"Suntalam" + "Antrasit" → "Suntalam Antrasit"."""
    return " ".join(bit for bit in (str(kind).strip(), str(colour).strip()) if bit)


@dataclass(frozen=True)
class BoardMaterial:
    name: str                       # what parts, stock pieces and sheets refer to
    type: str                       # Suntalam, MDF Lam, MDF Lake… (the stock's tabs)
    colour: str = ""                # Antrasit, Ceviz… ("": the plain board)
    hex: str = ""                   # #rrggbb drawn in 3D and on the swatches ("": the model's part colours)
    code: str = ""                  # the maker's decor code
    grain: bool = False
    note: str = ""
    photo: str = ""                 # the decor's photo (a file of the data folder's decors), for the render
    size: float = 0.0               # mm one photo covers on the board (0: 1000 mm)
    hatch: str = ""                 # November 2026: its section hatch (``domain.hatches``); "" = from its words

    def check(self) -> "BoardMaterial":
        name = str(self.name).strip() or default_name(self.type, self.colour)
        kind = str(self.type).strip()
        if not name or len(name) > MAX_NAME or not kind or len(kind) > MAX_NAME:
            raise FurnitureError(tr("A material needs a type and a name of 1–{count} characters.", count=MAX_NAME))
        if self.hex and not COLOR.fullmatch(str(self.hex)):
            raise FurnitureError(tr("{name}: the colour must be written #rrggbb.", name=name))
        from mobilya.domain.hatches import KINDS
        if self.hatch and self.hatch not in KINDS and not (self.hatch.startswith("pat:") and len(self.hatch) > 4):
            raise FurnitureError(tr("{name}: unknown hatch {hatch}.", name=name, hatch=self.hatch))
        size = self.size
        if isinstance(size, bool) or not isinstance(size, (int, float)) or not 0 <= size <= 10000:
            raise FurnitureError(tr("{name}: the decor photo covers 0–10000 mm.", name=name))
        return replace(self, name=name, type=kind, colour=str(self.colour).strip(), hex=str(self.hex).lower(),
                       code=str(self.code).strip(), grain=bool(self.grain), note=str(self.note).strip(),
                       photo=str(self.photo).strip(), size=float(size), hatch=str(self.hatch or ""))

    def to_json(self) -> dict:
        data = {"name": self.name, "type": self.type}
        for key in ("colour", "hex", "code", "note", "photo", "size", "hatch"):
            if getattr(self, key):
                data[key] = getattr(self, key)
        if self.grain:
            data["grain"] = True
        return data

    @classmethod
    def from_json(cls, data: dict) -> "BoardMaterial":
        return cls(str(data.get("name", "")), str(data["type"]), str(data.get("colour", "")),
                   str(data.get("hex", "")), str(data.get("code", "")), bool(data.get("grain", False)),
                   str(data.get("note", "")), str(data.get("photo", "")), float(data.get("size", 0.0) or 0.0),
                   str(data.get("hatch", "") or "")).check()


def checked(materials: Iterable[Any]) -> list[BoardMaterial]:
    """Every entry checked, each name once (case and spaces do not make another material)."""
    result, seen = [], set()
    for material in materials:
        material = material.check()
        key = " ".join(material.name.split()).casefold()
        if key in seen:
            raise FurnitureError(tr("The material {name} is in the list twice.", name=material.name))
        seen.add(key)
        result.append(material)
    return result


_INDEXES: list = []        # November 2026: (the materials, {name key: the first of that name}), the last few lists


def find(materials: Iterable[BoardMaterial], name: str) -> BoardMaterial | None:
    """The material of a name (spaces and case aside), the first of the list. November 2026: looked up in an index
    of the list, made again when the list changes (a refresh asked thousands of times, walking it each time)."""
    items = materials if isinstance(materials, (list, tuple)) else list(materials)
    key = " ".join(str(name).split()).casefold()
    for kept, index in _INDEXES:
        if len(kept) == len(items) and all(a is b for a, b in zip(kept, items)):
            return index.get(key)
    index: dict = {}
    for material in items:
        index.setdefault(" ".join(material.name.split()).casefold(), material)
    _INDEXES.insert(0, (tuple(items), index))
    del _INDEXES[8:]
    return index.get(key)


def types(materials: Iterable[BoardMaterial], extra: Iterable[str] = ()) -> list[str]:
    """The types in the order they first come, then the types of other names (``extra``: stock or part materials)."""
    materials = list(materials)
    found = list(dict.fromkeys(m.type for m in materials))
    for name in extra:
        kind = type_of(materials, name)
        if kind not in found:
            found.append(kind)
    return found


def type_of(materials: Iterable[BoardMaterial], name: str) -> str:
    """The type of a material name: its entry's, else the longest known type it starts with, else the name."""
    materials = list(materials)
    entry = find(materials, name)
    if entry is not None:
        return entry.type
    text = " ".join(str(name).split())
    known = sorted({m.type for m in materials}, key=len, reverse=True)
    return next((kind for kind in known if text.casefold() == kind.casefold()
                 or text.casefold().startswith(kind.casefold() + " ")), text)


def names(materials: Iterable[BoardMaterial]) -> list[str]:
    return [m.name for m in materials]
