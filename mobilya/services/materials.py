"""Sheet/edge-band/hardware catalog. Shipped defaults + user overrides (prices).

Stage F: material libraries per country (``data/material_libraries/<code>.json``: board makers' products with
their sheet sizes and thicknesses, never prices) are added to the shipped sheets when the user chooses them;
the supplier hardware systems (``domain/suppliers.py``) live in the same catalog, the user's own and changed
ones in ``materials.local.json`` like the appliances.
"""
from dataclasses import asdict, dataclass, field, replace
from functools import lru_cache
import json
import math
import shutil
from pathlib import Path
from typing import Any

from mobilya.domain import material_names, suppliers
from mobilya.domain.appliances import DEFAULT_APPLIANCES, DEFAULTS_BY_KEY, ApplianceType, find_type, merge_types
from mobilya.errors import FurnitureError
from mobilya.services import board_materials, region
from mobilya.services.board_materials import BoardMaterial
from mobilya.services.edge_bands import EdgeBand, checked
from mobilya.i18n import tr

DEFAULT_SHEET_LENGTH = 2800
DEFAULT_SHEET_WIDTH = 2100
LIBRARY_DIR = Path(__file__).resolve().parents[1] / "data" / "material_libraries"
MATERIAL_LIBRARY_FORMAT = "mobilya-material-library"
SHEET_INFO = ("brand", "kind", "product", "source")       # stage F: written only when given
# Board types of the material libraries (English source texts, translated when shown).
SHEET_KINDS = {"mdf": "MDF", "mdf_lam": "Melamine-faced MDF (MDF lam)", "particleboard": "Particleboard (chipboard)",
               "melamine_particleboard": "Melamine-faced particleboard", "plywood": "Plywood", "hdf": "HDF",
               "high_gloss": "High-gloss panel", "matt_lacquer": "Matt lacquered panel",
               "foil_mdf": "Foil-faced MDF (PVC/PET)", "acrylic": "Acrylic-faced MDF",
               "compact": "Compact laminate (HPL)"}


SYSTEM_LISTS = {"hinge": "hinges", "runner": "runners", "sliding": "sliding"}   # supplier kind -> list

@dataclass(frozen=True)
class SheetMaterial:
    material: str
    thickness: float
    length: float = DEFAULT_SHEET_LENGTH
    width: float = DEFAULT_SHEET_WIDTH
    price: float = 0.0          # per full sheet
    grain: bool = False         # decor/grain runs along the sheet length
    known: bool = True          # False: not in the catalog, defaults were used
    # Stage F: where a library sheet comes from (empty for the shipped and the user's own sheets).
    brand: str = ""
    kind: str = ""              # SHEET_KINDS
    product: str = ""
    source: str = ""
    # December 2026: the other sizes this board is bought in, (length, width, price per sheet) each; the plan takes
    # the size that costs least for the parts (``nesting``).
    others: tuple = ()

    @property
    def sizes(self) -> tuple[tuple[float, float, float], ...]:
        """Every size it is bought in, (length, width, price), its own first."""
        return ((self.length, self.width, self.price), *self.others)

    def in_size(self, length: float, width: float, price: float) -> "SheetMaterial":
        """The board in this one size only."""
        return replace(self, length=length, width=width, price=price, others=())

    def _check_others(self) -> None:
        try:
            others = tuple((float(l), float(w), float(p)) for l, w, p in self.others)
        except (TypeError, ValueError):
            others = ((0.0, 0.0, 0.0),)
        for length, width, price in others:
            if not (0 < length < math.inf and 0 < width < math.inf):
                raise FurnitureError(tr("Catalog: {material} {field} must be positive.",
                                        material=material_names.shown(self.material), field="others"))
            if not 0 <= price < math.inf:
                raise FurnitureError(tr("Catalog: the price of {material} cannot be negative.",
                                        material=material_names.shown(self.material)))
        object.__setattr__(self, "others", others)

    def __post_init__(self) -> None:
        self._check_others()
        for name in SHEET_INFO:
            value = getattr(self, name)
            if not isinstance(value, str) or len(value) > 300:
                raise FurnitureError(tr("Catalog: {material}: {field} must be a short text.", material=material_names.shown(self.material),
                                        field=name))
        for name in ("thickness", "length", "width"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise FurnitureError(tr("Catalog: {material} {field} must be positive.", material=material_names.shown(self.material),
                                        field=name))
        if isinstance(self.price, bool) or not isinstance(self.price, (int, float)) or not math.isfinite(self.price) or self.price < 0:
            raise FurnitureError(tr("Catalog: the price of {material} cannot be negative.", material=material_names.shown(self.material)))


def _key(material: str, thickness: float) -> tuple[str, float]:
    """A board as boards are compared: its material's name of today (December 2026: a maker's decor name of before
    is its colour's, ``domain.material_names``), any case, and its thickness."""
    return material_names.current(material.strip()).strip().casefold(), round(float(thickness), 3)


@dataclass
class Catalog:
    currency: str = "TL"
    kerf: float = 4.0           # saw blade
    trim: float = 10.0          # edge trimming on each sheet side
    premill: float = 0.0        # December 2026: the edge bander's pre-milling per banded edge (``cutlist.premill``)
    nest_goal: str = "waste"    # November 2026: the saw plan keeps the least waste or the biggest offcut ("offcut")
    sheets: list[SheetMaterial] = field(default_factory=list)
    band_prices: dict[str, float] = field(default_factory=dict)       # band thickness -> price / m
    hardware_prices: dict[str, float] = field(default_factory=dict)   # item name -> unit price
    labour: dict[str, Any] = field(default_factory=dict)   # stage E4: hourly rates, setup times, quote rates
    # Stage K: the appliance catalogue; shipped types plus the user's own (a local entry replaces a shipped one).
    appliances: list[ApplianceType] = field(default_factory=lambda: list(DEFAULT_APPLIANCES))
    # Stage F: supplier hinge and runner systems: the shipped libraries plus the user's own (local wins).
    hinges: list = field(default_factory=lambda: list(suppliers.shipped("hinge").values()))
    runners: list = field(default_factory=lambda: list(suppliers.shipped("runner").values()))
    sliding: list = field(default_factory=lambda: list(suppliers.shipped("sliding").values()))   # October 2026
    libraries: tuple = ()       # material libraries added to the sheets (codes, e.g. ("tr",))
    edge_bands: list = field(default_factory=list)   # the workshop's edge bands (``services.edge_bands.EdgeBand``)
    # October 2026: the workshop's board materials, a type and a colour each (``services.board_materials``).
    board_materials: list = field(default_factory=list)
    # Quality round (M1): why the user's own file could not be read, when this catalogue stands in for it. Such a
    # catalogue is never saved over the user's file (it lacks the user's prices, own hardware and labour rates).
    override_error: str = field(default="", compare=False, repr=False)

    def sheet_for(self, material: str, thickness: float) -> SheetMaterial:
        """The catalogue's sheet of a material and thickness: the one of that very name first, else one of a name
        of before or of today of the same board (December 2026: the makers' decor names became colours)."""
        wanted = _key(material, thickness)
        alike = None
        for sheet in self.sheets:
            if _key(sheet.material, sheet.thickness) == wanted:
                if sheet.material.strip().casefold() == material.strip().casefold():
                    return sheet
                alike = alike or sheet
        if alike is not None:
            return alike
        entry = self._material(material)
        return SheetMaterial(material, thickness, grain=bool(entry and entry.grain), known=False)

    def _material(self, name: str) -> BoardMaterial | None:
        """The workshop's entry of a name, else the decor colour of that name (looked up by name, not walked). A
        maker's decor name of before (December 2026) is its colour's of today: the workshop's entry of that name
        first."""
        from mobilya.services import decors
        entry = board_materials.find(self.board_materials, name)
        if entry is None and (today := material_names.current(name)) != name:
            entry = board_materials.find(self.board_materials, today)
        if entry is None and (decor := decors.find(name)) is not None:
            entry = decor.board_material()
        return entry

    def materials(self) -> list[BoardMaterial]:
        """The workshop's materials, then the decor colours (November 2026, ``services.decors``: shipped, never
        saved in the user's file); a name of the workshop's own list wins."""
        from mobilya.services import decors
        own = {" ".join(m.name.split()).casefold() for m in self.board_materials}
        return list(self.board_materials) + [m for m in decors.materials()
                                             if " ".join(m.name.split()).casefold() not in own]

    def band_price(self, thickness: float) -> float | None:
        return self.band_prices.get(f"{thickness:g}")

    def material_names(self) -> list[str]:
        """The sheets' and the material library's names."""
        found = {" ".join(name.split()).casefold(): name for name in [sheet.material for sheet in self.sheets]
                 + board_materials.names(self.materials())}
        return sorted(found.values(), key=str.casefold)

    def board_material(self, name: str) -> BoardMaterial:
        """The library's entry of a material name, or one made from the name (its type by ``type_of``)."""
        entry = self._material(name)
        if entry is not None:
            return entry
        kind = board_materials.type_of(self.board_materials, name)
        colour = " ".join(name.split())[len(kind):].strip() if kind != " ".join(name.split()) else ""
        return BoardMaterial(" ".join(name.split()), kind, colour, grain=self.sheet_for(name, 18).grain)

    def with_sheet(self, sheet: SheetMaterial) -> "Catalog":
        wanted = _key(sheet.material, sheet.thickness)
        sheets = [s for s in self.sheets if _key(s.material, s.thickness) != wanted] + [sheet]
        return replace(self, sheets=sorted(sheets, key=lambda s: (s.material.casefold(), s.thickness)))

    def appliance(self, key: str) -> ApplianceType | None:
        return find_type(self.appliances, key)

    def with_appliance(self, appliance: ApplianceType) -> "Catalog":
        return replace(self, appliances=merge_types(self.appliances, [appliance]))

    # --- stage F: supplier systems -----------------------------------------------------------------------
    def systems(self, kind: str) -> list:
        return getattr(self, SYSTEM_LISTS[kind])

    def system(self, kind: str, key: str):
        return suppliers.find(self.systems(kind), key)

    def with_system(self, system) -> "Catalog":
        """The catalog with a system added or replaced (the user's own; a shipped key is overridden locally)."""
        name = SYSTEM_LISTS[system.kind]
        return replace(self, **{name: suppliers.merge(getattr(self, name), [system])})

    def without_system(self, kind: str, key: str) -> "Catalog":
        """The user's own system removed; a changed shipped system goes back to the shipped values."""
        name = SYSTEM_LISTS[kind]
        shipped = suppliers.shipped(kind)
        kept = [s for s in getattr(self, name) if s.key != key]
        if key in shipped:
            kept.append(shipped[key])
        return replace(self, **{name: kept})

    def own_systems(self, kind: str) -> list:
        """Systems that are not the shipped ones: the user's own, imported or changed (kept in the local file)."""
        shipped = suppliers.shipped(kind)
        return [s for s in self.systems(kind) if shipped.get(s.key) != s]

    def to_json(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("hinges")
        data.pop("runners")
        data.pop("sliding")
        data.pop("libraries")
        data.pop("override_error")
        if data["nest_goal"] == "waste":    # the usual goal: the file stays as before
            data.pop("nest_goal")
        if not data["premill"]:             # no pre-milling: the file stays as before
            data.pop("premill")
        data["edge_bands"] = [band.to_json() for band in self.edge_bands]
        if not data["edge_bands"]:          # nothing of the user's: the shipped bands stay in use
            data.pop("edge_bands")
        data["board_materials"] = [material.to_json() for material in self.board_materials]
        if not data["board_materials"]:     # and the shipped materials
            data.pop("board_materials")
        for sheet in data["sheets"]:
            sheet.pop("known", None)
            if not sheet.get("others"):         # one size: the file stays as before
                sheet.pop("others", None)
            for name in SHEET_INFO:
                if not sheet.get(name):
                    sheet.pop(name, None)
        # Only the user's own or changed appliances are stored: shipped values can still improve with updates.
        data["appliances"] = [a.to_json() for a in self.appliances if DEFAULTS_BY_KEY.get(a.key) != a]
        if not data["appliances"]:
            data.pop("appliances")
        for kind, name in (("hinge", "hinge_systems"), ("runner", "runner_systems"), ("sliding", "sliding_systems")):
            own = [s.to_json() for s in self.own_systems(kind)]
            if own:
                data[name] = own
        return data

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Catalog":
        try:
            sheets = [SheetMaterial(**{k: v for k, v in item.items() if k != "known"}) for item in data.get("sheets", [])]
            catalog = cls(
                # December 2026: the shipped catalogue leaves it empty: the computer's region gives it (TL in Turkey).
                currency=str(data.get("currency", "TL"))[:8] or region.currency(),
                kerf=float(data.get("kerf", 4.0)), trim=float(data.get("trim", 10.0)),
                premill=float(data.get("premill", 0.0)),
                nest_goal=str(data.get("nest_goal", "waste")) if data.get("nest_goal") in ("waste", "offcut")
                else "waste",
                sheets=sheets,
                band_prices={str(k): float(v) for k, v in data.get("band_prices", {}).items()},
                hardware_prices={str(k): float(v) for k, v in data.get("hardware_prices", {}).items()},
                labour=dict(data.get("labour") or {}),
                appliances=merge_types(DEFAULT_APPLIANCES, [ApplianceType.from_json(item)
                                                            for item in data.get("appliances", [])]),
                hinges=suppliers.merge(suppliers.shipped("hinge").values(),
                                       [suppliers.HingeSystem.from_json(item) for item in data.get("hinge_systems", [])]),
                runners=suppliers.merge(suppliers.shipped("runner").values(),
                                        [suppliers.RunnerSystem.from_json(item)
                                         for item in data.get("runner_systems", [])]),
                sliding=suppliers.merge(suppliers.shipped("sliding").values(),
                                        [suppliers.SlidingSystem.from_json(item)
                                         for item in data.get("sliding_systems", [])]),
                edge_bands=checked(EdgeBand.from_json(item) for item in data.get("edge_bands", [])),
                board_materials=board_materials.checked(BoardMaterial.from_json(item)
                                                        for item in data.get("board_materials", [])),
            )
        except (TypeError, ValueError, AttributeError) as exc:
            raise FurnitureError(tr("The material catalog could not be read; check the JSON fields.")) from exc
        if not 0 <= catalog.kerf <= 10 or not 0 <= catalog.trim <= 50:
            raise FurnitureError(tr("Catalog: saw kerf must be 0–10 mm and edge trim 0–50 mm."))
        if not 0 <= catalog.premill <= 3:
            raise FurnitureError(tr("Catalog: the edge bander's pre-milling must be 0–3 mm."))
        if any(v < 0 or not math.isfinite(v) for v in [*catalog.band_prices.values(), *catalog.hardware_prices.values()]):
            raise FurnitureError(tr("Catalog: prices cannot be negative."))
        return catalog


def load_catalog(defaults: Path, overrides: Path | None = None, libraries: tuple | list = ()) -> Catalog:
    """Shipped defaults, then the chosen material libraries (stage F), then the user's local file (sheets matched
    by name+thickness; the user's prices and own sheets always win)."""
    try:
        base = json.loads(defaults.read_text(encoding="utf-8")) if defaults.is_file() else {}
        catalog = Catalog.from_json(base)
        catalog = with_libraries(catalog, libraries)
        if overrides is not None and overrides.is_file():
            local = Catalog.from_json(json.loads(overrides.read_text(encoding="utf-8")))
            for sheet in local.sheets:
                catalog = catalog.with_sheet(sheet)
            if local.labour:
                catalog.labour = local.labour
            catalog.appliances = merge_types(catalog.appliances, [a for a in local.appliances
                                                                  if DEFAULTS_BY_KEY.get(a.key) != a])
            catalog.hinges = suppliers.merge(catalog.hinges, local.own_systems("hinge"))
            catalog.runners = suppliers.merge(catalog.runners, local.own_systems("runner"))
            catalog.sliding = suppliers.merge(catalog.sliding, local.own_systems("sliding"))
            catalog.band_prices.update(local.band_prices)
            saved = json.loads(overrides.read_text(encoding="utf-8"))
            if "edge_bands" in saved:       # the user's list, once saved
                catalog.edge_bands = local.edge_bands
            if "board_materials" in saved:
                catalog.board_materials = local.board_materials
            catalog.hardware_prices.update(local.hardware_prices)
            catalog.currency, catalog.kerf, catalog.trim = local.currency, local.kerf, local.trim
            catalog.premill = local.premill
            catalog.nest_goal = local.nest_goal
    except json.JSONDecodeError as exc:
        raise FurnitureError(tr("The material catalog is not valid JSON.")) from exc
    from mobilya.services.cutlist import set_premill
    set_premill(catalog.premill)            # December 2026: every saw size from now on (cut list, labels, CNC)
    return catalog


def stand_in_catalog(defaults: Path, overrides: Path, libraries: tuple | list, error: str) -> Catalog:
    """Quality round (M1): the shipped catalogue (with the chosen libraries) while the user's own file cannot be
    read. It carries the reason, so ``save_catalog`` never writes it over the user's file."""
    try:
        catalog = load_catalog(defaults, None, libraries)
    except FurnitureError:
        catalog = Catalog()
    return replace(catalog, override_error=error or tr("The material catalog could not be read; check the JSON fields."))


def unreadable_reason(target: Path) -> str:
    """Why the user's own catalogue file cannot be read ("" when it can, or when there is none yet)."""
    if not target.is_file():
        return ""
    try:
        Catalog.from_json(json.loads(target.read_text(encoding="utf-8")))
    except json.JSONDecodeError:
        return tr("The material catalog is not valid JSON.")
    except (FurnitureError, OSError, UnicodeDecodeError, AttributeError) as exc:
        return str(exc)
    return ""


LOCKED = ("Your own catalogue file cannot be read ({reason}). Your prices, own hardware and labour rates were not "
          "loaded, so nothing is saved over the file: fix it (or rename it to start afresh), then restart FreeCAD or "
          "the API session. File: {path}")


def locked_message(target: Path, reason: str) -> str:
    return tr(LOCKED, reason=reason.rstrip("."), path=target)


def save_catalog(catalog: Catalog, target: Path) -> None:
    """Write the user's own catalogue file; the previous file is kept as ``<name>.bak``.

    Quality round (M1): refused (FurnitureError, nothing written) while the catalogue stands in for a file that could
    not be read, or when the file on disk cannot be read: saving would replace the user's prices, own hardware and
    labour rates with an almost empty catalogue."""
    reason = catalog.override_error or unreadable_reason(target)
    if reason:
        raise FurnitureError(locked_message(target, reason))
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(catalog.to_json(), ensure_ascii=False, indent=2), encoding="utf-8")
    if target.is_file():
        shutil.copy2(target, target.with_name(target.name + ".bak"))
    temporary.replace(target)


# --- stage F: material libraries per country ---------------------------------------------------------------
@dataclass(frozen=True)
class MaterialLibrary:
    """One country's board products: sheets with their real sizes and thicknesses, never prices."""
    code: str
    name: str
    note: str
    sources: tuple
    sheets: tuple
    bands: tuple = ()           # edge band thicknesses the makers offer (prices are the user's)


def read_material_library(data: dict[str, Any]) -> MaterialLibrary:
    if not isinstance(data, dict) or data.get("format") != MATERIAL_LIBRARY_FORMAT:
        raise FurnitureError(tr("This is not a Freeniture material library file."))
    try:
        rows = [SheetMaterial(**{k: v for k, v in item.items() if k != "known"}) for item in data.get("sheets", [])]
        if any(row.price for row in rows):
            raise FurnitureError(tr("A material library carries no prices; enter them in the cost table."))
        bands = tuple(float(v) for v in data.get("bands", ()))
        sources = tuple(suppliers.Source(**item) for item in data.get("sources", ()))
        return MaterialLibrary(str(data["code"]), str(data["name"]), str(data.get("note", "")), sources, tuple(rows),
                               bands)
    except (KeyError, TypeError, ValueError) as exc:
        raise FurnitureError(tr("The material library could not be read; check the JSON fields.")) from exc


@lru_cache(maxsize=1)
def material_libraries() -> tuple[MaterialLibrary, ...]:
    """The material libraries that come with Freeniture, by code (``tr``, ``eu``)."""
    return tuple(read_material_library(json.loads(path.read_text(encoding="utf-8")))
                 for path in sorted(LIBRARY_DIR.glob("*.json")))


def material_library(code: str) -> MaterialLibrary | None:
    return next((library for library in material_libraries() if library.code == code), None)


def with_libraries(catalog: Catalog, codes: tuple | list) -> Catalog:
    """The catalog with the sheets of the chosen libraries added (unknown codes are left out); band thicknesses
    the libraries offer get a price line (0 = not priced yet)."""
    chosen = [library for code in codes or () if (library := material_library(code)) is not None]
    if not chosen:
        return catalog
    for library in chosen:
        for sheet in library.sheets:
            if not catalog.sheet_for(sheet.material, sheet.thickness).known:
                catalog = catalog.with_sheet(sheet)
        for thickness in library.bands:
            catalog.band_prices.setdefault(f"{thickness:g}", 0.0)
    catalog.libraries = tuple(library.code for library in chosen)
    return catalog


def kind_name(kind: str) -> str:
    return tr(SHEET_KINDS[kind]) if kind in SHEET_KINDS else ""
