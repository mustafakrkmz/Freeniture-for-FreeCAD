"""The workshop's own boards by their sheet size (November 2026): standard sizes to pick, sheets kept in the catalogue.

A board of the catalogue is a material in a thickness with its sheet size (length along the grain × width), its price
per sheet and whether its decor has a direction (``services.materials.SheetMaterial``). The saw plan nests on that
size, the cost table prices by it. Before, a board without a sheet of its own was taken as 2800 × 2100; here the
workshop enters its boards with one click per size, several thicknesses at once.

The standard sizes are the ones the trade buys (length × width, mm). Their notes say where each is usual, not which
maker sells what: a maker's own size is entered as a size of one's own and offered again from then on.
"""
from dataclasses import dataclass, replace
from typing import Iterable

from mobilya.services.materials import Catalog, SheetMaterial, _key


@dataclass(frozen=True)
class SheetSize:
    length: float               # along the grain (the sheet's long side)
    width: float
    note: str = ""              # English source text, translated when shown

    @property
    def key(self) -> tuple[float, float]:
        return round(float(self.length), 1), round(float(self.width), 1)

    @property
    def area(self) -> float:
        return self.length * self.width / 1e6


STANDARD_SIZES = (
    SheetSize(2800, 2100, "Particleboard and melamine MDF, usual in Turkey (210 × 280 cm)"),
    SheetSize(3660, 1830, "Particleboard, the long sheet (183 × 366 cm)"),
    SheetSize(2800, 2070, "Decor boards, usual in Europe (207 × 280 cm)"),
    SheetSize(2440, 1220, "MDF, plywood, HDF: 4 × 8 feet (122 × 244 cm)"),
    SheetSize(2500, 1250, "Plywood, usual in Europe (125 × 250 cm)"),
    SheetSize(3050, 1220, "Plywood, HPL: 4 × 10 feet (122 × 305 cm)"),
    SheetSize(4100, 650, "Laminate worktop (65 × 410 cm)"),
)
# The thicknesses offered one click away (mm); any other is typed.
BOARD_THICKNESSES = (3, 5, 8, 12, 16, 18, 22, 25, 30, 38)
OWN_SIZE = "A size of your own, entered before"


def same(a: tuple[float, float], b: tuple[float, float]) -> bool:
    """One size, whichever way round it is written (1830 × 3660 is 3660 × 1830)."""
    return sorted(round(float(v), 1) for v in a) == sorted(round(float(v), 1) for v in b)


def standard(length: float, width: float) -> SheetSize | None:
    return next((s for s in STANDARD_SIZES if same(s.key, (length, width))), None)


def size_choices(catalog: Catalog, extra: Iterable[tuple[float, float]] = ()) -> list[SheetSize]:
    """The standard sizes, then every other size the catalogue's boards (and ``extra``) have, each once."""
    found = list(STANDARD_SIZES)
    for length, width in [size[:2] for s in catalog.sheets for size in s.sizes] + list(extra):
        if not any(same(f.key, (length, width)) for f in found):
            found.append(SheetSize(float(length), float(width), OWN_SIZE))
    return found


def price_per_m2(sheet: SheetMaterial) -> float:
    area = sheet.length * sheet.width / 1e6
    return sheet.price / area if area > 0 else 0.0


def put(catalog: Catalog, material: str, thicknesses: Iterable[float], length: float, width: float,
        price: float | None = None, grain: bool | None = None, add: bool = False,
        instead: tuple[float, float] | None = None) -> Catalog:
    """The catalogue with this material's boards in these thicknesses at this sheet size. A board it has keeps what
    is not given (its price when ``price`` is None, its maker and source); a new one starts at the given price.
    Raises FurnitureError for a wrong size or price (``SheetMaterial`` checks it).

    December 2026: a board may be bought in several sizes. A size it has already takes the price; a new size takes the
    place of ``instead`` (its first size when not given), or with ``add`` joins the sizes it has."""
    name = " ".join(str(material).split())
    for thickness in sorted({round(float(t), 3) for t in thicknesses}):
        old = next((s for s in catalog.sheets if _key(s.material, s.thickness) == _key(name, thickness)), None)
        if old is not None:
            sizes = list(old.sizes)
            index = next((i for i, size in enumerate(sizes) if same(size[:2], (length, width))), None)
            if index is None and add:
                index = len(sizes)
                sizes.append((0.0, 0.0, 0.0))
            elif index is None:
                index = next((i for i, size in enumerate(sizes) if instead and same(size[:2], instead)), 0)
            sizes[index] = (float(length), float(width), sizes[index][2] if price is None else float(price))
            sheet = _with_sizes(replace(old, known=True, grain=old.grain if grain is None else bool(grain)), sizes)
        else:
            sheet = SheetMaterial(name, thickness, float(length), float(width), float(price or 0.0),
                                  bool(grain) if grain is not None else catalog.board_material(name).grain)
        catalog = catalog.with_sheet(sheet)
    return catalog


def _with_sizes(sheet: SheetMaterial, sizes: list) -> SheetMaterial:
    (length, width, price), *others = sizes
    return replace(sheet, length=length, width=width, price=price, others=tuple(others))


def remove(catalog: Catalog, material: str, thickness: float, size: tuple[float, float] | None = None) -> Catalog:
    """The catalogue without this board (one shipped with the program comes back with its own size when the program
    starts again), or without this ``size`` of a board bought in several."""
    wanted = _key(material, thickness)
    sheet = next((s for s in catalog.sheets if _key(s.material, s.thickness) == wanted), None)
    if sheet is not None and size is not None:
        left = [s for s in sheet.sizes if not same(s[:2], size)]
        if left:
            return catalog.with_sheet(_with_sizes(sheet, left))
    return replace(catalog, sheets=[s for s in catalog.sheets if _key(s.material, s.thickness) != wanted])
