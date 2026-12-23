"""Material cost estimate from nesting, edge banding and hardware. Prices are the user's."""
from dataclasses import dataclass, replace
from typing import Iterable

from mobilya.domain.material_names import shown as material_label
from mobilya import i18n
from mobilya import units
from mobilya.domain.hardware import HardwareItem
from mobilya.i18n import tr
from mobilya.services.cutlist import CutlistRow, band_usage
from mobilya.services.edge_bands import find, for_part
from mobilya.services.materials import Catalog
from mobilya.services.nesting import NestingResult


@dataclass(frozen=True)
class CostLine:
    category: str
    description: str
    quantity: float
    unit: str
    unit_price: float | None
    key: tuple = ()   # catalog entry the price belongs to
    included: bool = True   # November 2026: the user may leave a line out of the total (e.g. hardware the customer buys)

    @property
    def total(self) -> float:
        return self.quantity * (self.unit_price or 0.0)

    @property
    def priced(self) -> bool:
        return bool(self.unit_price)


@dataclass(frozen=True)
class CostEstimate:
    lines: list[CostLine]
    currency: str

    @property
    def total(self) -> float:
        """The lines counted (``included``)."""
        return sum(line.total for line in self.lines if line.included)

    @property
    def left_out(self) -> list[CostLine]:
        return [line for line in self.lines if not line.included]

    @property
    def unpriced(self) -> list[CostLine]:
        return [line for line in self.lines if line.included and not line.priced]

    def choosing(self, excluded: Iterable[tuple], extra: Iterable[CostLine] = ()) -> "CostEstimate":
        """The estimate with more lines (the boxes) and the lines whose ``key`` is in ``excluded`` left out."""
        left = {tuple(key) for key in excluded}
        return CostEstimate([replace(line, included=tuple(line.key) not in left)
                             for line in [*self.lines, *extra]], self.currency)


def merge_hardware(items: Iterable[HardwareItem]) -> list[HardwareItem]:
    """Sum quantities by key; first name/unit wins (all are the same item)."""
    merged: dict[str, HardwareItem] = {}
    for item in items:
        known = merged.get(item.key)
        merged[item.key] = HardwareItem(item.key, item.name, item.quantity + (known.quantity if known else 0),
                                        item.unit, price=item.price)
    return list(merged.values())


def estimate(rows: list[CutlistRow], nesting: NestingResult, hardware: Iterable[HardwareItem],
             catalog: Catalog) -> CostEstimate:
    lines = []
    counts: dict[tuple, int] = {}
    for layout in nesting.layouts:          # December 2026: a line per size of a board bought in several
        sheet = catalog.sheet_for(layout.material, layout.thickness)
        size = next((i for i, s in enumerate(sheet.sizes) if s[:2] == (layout.sheet_length, layout.sheet_width)), 0)
        key = (layout.material, layout.thickness, size)
        counts[key] = counts.get(key, 0) + 1
    for (material, thickness, size), count in sorted(counts.items()):
        length, width, price = catalog.sheet_for(material, thickness).sizes[size]
        key = ("sheet", material, thickness) + ((length, width) if size else ())
        lines.append(CostLine(tr("Sheet"), f"{material_label(material)} {i18n.number(thickness)} mm ({units.size(length)}×"
                                           f"{units.size(width)})", count, tr("sheets"), price or None, key))
    bands: dict[tuple[float, str], float] = {}
    for (thickness, code), metres in band_usage(rows).items():
        band = for_part(catalog.edge_bands, code, thickness)        # the boards' own band, or the thickness's default
        key = (thickness, band.code if band is not None else "")
        bands[key] = bands.get(key, 0.0) + metres
    for (thickness, code), metres in sorted(bands.items()):
        band = find(catalog.edge_bands, code)
        # 10 % allowance for trimming the band at the ends.
        if band is not None:
            lines.append(CostLine(tr("Edge band"), tr("Edge band {band} (+10% waste)", band=band.text),
                                  round(metres * 1.1, 2), "m", band.price or catalog.band_price(thickness) or None,
                                  ("band", thickness, code)))
            continue
        lines.append(CostLine(tr("Edge band"), tr("PVC edge band {thickness} mm (+10% waste)",
                                                  thickness=f"{thickness:g}"), round(metres * 1.1, 2), "m",
                              catalog.band_price(thickness) or None, ("band", thickness)))
    for item in merge_hardware(hardware):
        lines.append(CostLine(tr("Hardware"), item.name, item.quantity, item.unit,
                              catalog.hardware_prices.get(item.key) or item.price or None, ("hardware", item.key)))
    return CostEstimate(lines, catalog.currency)
