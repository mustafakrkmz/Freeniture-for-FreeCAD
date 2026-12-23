from collections import Counter
import csv
import re
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Iterable

from mobilya import units
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import model_plan
from mobilya.domain.material_names import shown, supplier
from mobilya.domain.panel import Panel
from mobilya.domain.production import join_ids, part_code, production_id, worktop_id
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

# December 2026: an edge bander that pre-mills takes this much off every edge before it bands it, so the saw leaves
# it on (the catalogue's ``premill``, set where the catalogue is loaded or changed; 0: the band thickness only).
_PREMILL = {"mm": 0.0}
PREMILL_RANGE = (0.0, 3.0)


def set_premill(mm: float) -> None:
    low, high = PREMILL_RANGE
    _PREMILL["mm"] = min(max(float(mm or 0.0), low), high)


def premill() -> float:
    return _PREMILL["mm"]


# The first six columns are the v0.2 contract; new columns are appended (stage E1: the part ID; October 2026: the
# edge band's code, and for a board cut to a shape its kind, its corners and its edges' lengths; November 2026: its
# edge profiles; December 2026: the supplier's names of a decor colour's board, for the sheet order).
FIELDS = ("part_name", "quantity", "length", "width", "thickness", "material",
          "cabinet", "band_length", "band_width", "grain", "cut_length", "cut_width", "holes", "part_id",
          "band_code", "shape", "outline", "edge_lengths", "profiles", "supplier")
def GRAIN_TEXT() -> dict[str, str]:  # noqa: N802 - kept as the established name
    """Grain direction words in the active language."""
    return {"length": tr("along length"), "width": tr("along width"), "": ""}


@dataclass(frozen=True)
class CutlistRow:
    part_name: str
    quantity: int
    length: float
    width: float
    thickness: float
    material: str
    cabinet: str = ""
    band_length: int = 0          # banded edges running along the length
    band_width: int = 0           # banded edges running along the width
    grain: str = ""               # "length" | "width" | ""
    band_thickness: float = 0.0
    role: str = ""
    group: str = ""
    holes: int = 0                # drilled holes in this part (0 = no drilling)
    part_id: str = ""             # production ID(s), e.g. "M1-D3-07" (stage E1); grouped rows list theirs
    # Stage BP4: a board cut to a shape from its rectangle (a trapezoid, a triangle, a bevelled edge): its kind, its
    # outline in (length, width) at the finished size, which edges of the outline are banded, and the banded length
    # of one piece along its true edges (an angled edge is longer than the rectangle's side).
    shape: str = ""
    outline: tuple = ()
    outline_bands: tuple = ()
    band_mm: float = 0.0
    band_code: str = ""           # the board's own edge band (``services.edge_bands``); "" = the default
    # Interlocking joints (CNC): the slots cut through the board, ((u0, v0, u1, v1), …), and the dog-bone holes at
    # their inner corners, ((u, v, diameter), …), on its face in (length, width) like ``outline``; the saw size stays
    # the rectangle.
    slots: tuple = ()
    reliefs: tuple = ()
    profiles: str = ""            # November 2026: its chamfers, roundovers and coves ("Pah 3 (L1·A); R6 (S2·B)")
    # November 2026: a cabinet board's own shape (``board_shape``): ``shape`` says it in words ("R50 (S1·L1)"), this
    # keeps two shapes apart that read alike (two own outlines); the blank stays the rectangle.
    shape_key: str = ""

    @property
    def band_allowance(self) -> float:
        """What one banded edge takes off the saw size: the band, less the edge bander's pre-milling."""
        return self.band_thickness - _PREMILL["mm"] if self.band_thickness else 0.0

    @property
    def cut_length(self) -> float:
        """Saw size: edges banded at the ends of the length shorten it (by the band, less the pre-milling)."""
        return self.length - self.band_allowance * self.band_width

    @property
    def cut_width(self) -> float:
        return self.width - self.band_allowance * self.band_length

    @property
    def area_m2(self) -> float:
        return self.length * self.width * self.quantity / 1e6

    @property
    def band_meters(self) -> float:
        if self.band_mm:                  # stage BP4: along the true edges of a shaped board
            return self.band_mm * self.quantity / 1000
        return (self.band_length * self.length + self.band_width * self.width) * self.quantity / 1000


def from_model(model: dict[str, Any], unit_id: str = "") -> list[CutlistRow]:
    """Rows from the inspected native FreeCAD model; metadata comes from the domain by role.

    `unit_id` (e.g. ``M1-D3``) gives every row its production ID ``M1-D3-<part number>``.
    """
    parameters = model.get("parameters")
    spec = Cabinet(**parameters) if parameters else None
    if spec is not None:                             # a hung cabinet's sides show their bottom edges
        spec = spec.placed((model.get("placement") or {}).get("z", 0.0))
    domain = {part.role: part for part in spec.parts()} if spec else {}
    holes: dict[str, int] = {}
    profiles: dict[str, str] = {}
    if spec is not None:
        for hole in model_plan(model, spec).holes:       # stage BP3: with the holes of bound parts' joints
            holes[hole.role] = holes.get(hole.role, 0) + 1
        profiles = profile_texts(spec)
    shapes = shape_texts(spec) if spec is not None else {}
    cabinet = model.get("label", "")
    rows = []
    for part in model["parts"]:
        if not part["valid"] or part["solid_count"] != 1:
            raise FurnitureError(tr("The cut list needs valid single-solid panels."))
        size = part["size_mm"]
        if len(size) != 3:
            raise FurnitureError(tr("The panel dimensions could not be read."))
        meta = domain.get(part.get("role", ""))
        if meta is not None and meta.bought:     # November 2026: a metal drawer side is bought, not cut
            continue
        if meta is not None:
            # Same metadata, real native dimensions.
            actual = replace(meta, size=tuple(float(v) for v in size), thickness_axis=part["thickness_axis"])
            if meta.bends:              # November 2026: a bent board is cut as its flat blank
                flat = list(actual.size)
                flat[meta.bends[0].a] += sum(bend.developed for bend in meta.bends)
                actual = replace(actual, size=tuple(flat))
            elif meta.arc is not None:  # the lining inside an arc: a strip of flexible board
                flat = [0.0, 0.0, 0.0]
                flat[meta.arc.t], flat[meta.arc.a] = meta.arc.thickness, meta.arc.length
                flat[meta.arc.h] = meta.size[meta.arc.h]
                actual = replace(meta, size=tuple(flat))
            length, width, thickness = actual.cut_dimensions
            spec = Panel(length, width, thickness)
            band_length, band_width = actual.band_counts
            rows.append(CutlistRow(meta.display_name, 1, spec.length, spec.width, spec.thickness, part["material"],
                                   cabinet, band_length, band_width, actual.grain_direction,
                                   meta.band_thickness, meta.role, meta.group, holes.get(meta.role, 0),
                                   production_id("", unit_id, part_code(meta.role)) if unit_id else "",
                                   band_code=meta.band_code, profiles=profiles.get(meta.role, ""),
                                   shape=shapes.get(meta.role, ("", ""))[0],
                                   shape_key=shapes.get(meta.role, ("", ""))[1]))
            continue
        axis = "XYZ".index(part["thickness_axis"])
        edges = sorted((v for i, v in enumerate(size) if i != axis), reverse=True)
        spec = Panel(edges[0], edges[1], size[axis])
        role = part.get("role", "")
        rows.append(CutlistRow(part["label"], 1, spec.length, spec.width, spec.thickness, part["material"], cabinet,
                               part_id=production_id("", unit_id, part_code(role)) if unit_id and role else ""))
    return rows


def shape_texts(spec: Cabinet) -> dict[str, tuple[str, str]]:
    """Role -> (its own shape in a few words, its exact text) for the boards cut to a shape (November 2026)."""
    from mobilya.domain.board_shape import summary
    shaped = spec.board_shapes()
    table = spec.overrides_by_role()
    found = {}
    for role, outline in shaped.items():
        own = table.get(role, {}).get("shape")
        if own and (role, "shape") not in spec.blocked_exceptions():
            found[role] = (summary(own), own)
        else:                           # cut round a bent edge (November 2026)
            found[role] = (tr("round the bent edge"), repr(outline))
    for part in spec.parts():           # a bent board: its kerfs
        if part.bends:
            words = "; ".join(tr("bent at the {end}: {kerfs}", end=tr(b.end), kerfs=b.kerfs.text())
                              for b in part.bends)
            found[part.role] = (words, repr(part.bends))
        elif part.arc is not None:
            found[part.role] = (tr("flexible board round the arc"), repr(part.arc))
    return found


def profile_texts(spec: Cabinet) -> dict[str, str]:
    """Role -> its edge profiles in a few words, with the edge and the face ("Pah 3 (L1·A); R6 (S2·B)"); a front's
    Formniture design first, by its name (November 2026)."""
    from mobilya.domain.formniture_link import design_name, edge_operations
    from mobilya.domain.operations import PROFILE_KINDS, parse_operations, short_name
    blocked = spec.blocked_exceptions()
    machined = spec.front_machining()
    result = {}
    for role, own in spec.overrides_by_role().items():
        found = []
        if role in machined:
            found.append(tr("Formniture: {name}", name=design_name(own["design"])))
            found += [f"{short_name(op)} ({op.edge}·{op.face})" for op in edge_operations(machined[role])][:1]
        if "ops" in own and (role, "ops") not in blocked:
            found += [f"{short_name(op)} ({op.edge}·{op.face})" for op in parse_operations(own["ops"])
                      if op.kind in PROFILE_KINDS]
        if found:
            result[role] = "; ".join(found)
    return result


def worktop_rows(worktops: Iterable[dict[str, Any]], project_code: str = "") -> list[CutlistRow]:
    """One row per worktop board (as read from the model): length along the run, the decor along it."""
    rows = []
    for piece in worktops:
        if not piece.get("valid", True) or piece.get("solid_count", 1) != 1:
            raise FurnitureError(tr("The cut list needs valid single-solid panels."))
        sx, sy, thickness = (float(v) for v in piece["size_mm"])
        length, width = (sx, sy) if piece.get("axis", "X" if sx >= sy else "Y") == "X" else (sy, sx)
        rows.append(CutlistRow(piece["label"], 1, length, width, thickness, piece["material"],
                               ", ".join(piece.get("cabinets", ())), 0, 0, "length", 0.0, piece["role"], "worktop",
                               part_id=worktop_id(project_code, piece["role"]) if project_code else ""))
    return rows


def unit_ids(models: Iterable[dict[str, Any]], project_code: str) -> dict[str, str]:
    """``{cabinet name: "M1-D3"}`` for every cabinet of the project (see domain.production)."""
    from mobilya.domain.production import cabinet_codes, fixed_numbers
    models = list(models)
    names = [model.get("name", "") for model in models]
    codes = cabinet_codes(names, fixed_numbers(models))
    return {name: production_id(project_code, code, "") for name, code in codes.items()}


def from_project(models: Iterable[dict[str, Any]], worktops: Iterable[dict[str, Any]] = (),
                 project_code: str = "") -> list[CutlistRow]:
    """Every row of the project; with a project code every row carries its production ID."""
    models = list(models)
    units = unit_ids(models, project_code) if project_code else {}
    rows = [row for model in models for row in from_model(model, units.get(model.get("name", ""), ""))]
    return rows + worktop_rows(worktops, project_code)


def _join_names(names: list[str], limit: int = 3) -> str:
    unique = list(dict.fromkeys(names))
    return ", ".join(unique[:limit]) + (f" +{len(unique) - limit}" if len(unique) > limit else "")


def group_rows(rows: Iterable[CutlistRow]) -> list[CutlistRow]:
    """Identical saw parts (size, material, banding, grain) collapse into one row."""
    groups: dict[tuple, list[CutlistRow]] = {}
    for row in rows:
        key = (row.material.casefold(), row.thickness, row.length, row.width, row.band_length,
               row.band_width, row.grain, row.band_thickness, row.holes, row.shape, row.outline, row.band_mm,
               row.band_code, row.slots, row.reliefs, row.profiles, row.shape_key)
        groups.setdefault(key, []).append(row)
    merged = []
    for members in groups.values():
        first = members[0]
        merged.append(replace(
            first, part_name=_join_names([m.part_name for m in members]),
            cabinet=_join_names([m.cabinet for m in members if m.cabinet]),
            quantity=sum(m.quantity for m in members),
            role="" if len({m.role for m in members}) > 1 else first.role,
            part_id=join_ids(m.part_id for m in members),
        ))
    return sorted(merged, key=lambda r: (r.material.casefold(), -r.thickness, -r.length, -r.width))


def band_usage(rows: Iterable[CutlistRow]) -> dict[tuple[float, str], float]:
    """Edge band metres per (band thickness, the boards' own band code or "")."""
    totals: dict[tuple[float, str], float] = {}
    for row in rows:
        if row.band_meters:
            key = (row.band_thickness, row.band_code)
            totals[key] = totals.get(key, 0.0) + row.band_meters
    return totals


def band_totals(rows: Iterable[CutlistRow]) -> dict[float, float]:
    """Edge band metres per band thickness."""
    totals: dict[float, float] = {}
    for row in rows:
        if row.band_meters:
            totals[row.band_thickness] = totals.get(row.band_thickness, 0.0) + row.band_meters
    return totals


def _number(value: float) -> str:
    return format(value, ".12g")


# ---------------------------------------------------------------- CSV profiles (stage E1)
PROFILES = ("generic", "optimizer", "excel", "custom")
# Cut-optimiser import: English ASCII headers, comma, decimal point, UTF-8 without BOM. Lengths are the SAW
# sizes (edge band thickness already subtracted); EdgeL1…W2 give the band thickness of each edge (empty = none).
OPTIMIZER_FIELDS = ("Length", "Width", "Quantity", "Material", "Thickness", "Label", "Grain", "CanRotate",
                    "EdgeL1", "EdgeL2", "EdgeW1", "EdgeW2", "Name", "Cabinet", "EdgeBand")
EDGE_NAMES = ("L1", "L2", "W1", "W2")
# Languages whose Excel uses a decimal comma and a semicolon list separator.
DECIMAL_COMMA = {"tr", "de", "fr", "es", "it", "nl", "pt", "ru"}


def profile_name(profile: str) -> str:
    return {"generic": tr("Generic (all columns)"), "optimizer": tr("Cut optimiser import"),
            "excel": tr("Excel (local decimal sign)"), "custom": tr("My columns (Excel)")}.get(profile, profile)


def profile_help(profile: str) -> str:
    return {
        "generic": tr("Every column Freeniture knows, semicolon-separated, decimal point. Good for archiving and for "
                      "your own spreadsheets."),
        "optimizer": tr("Columns most cutting optimisers import: saw length and width (band already subtracted), "
                        "quantity, material, thickness, label = part ID, grain and whether the part may be rotated, "
                        "band thickness on each edge L1, L2, W1, W2. Comma-separated, decimal point."),
        "excel": tr("Opens directly in Excel with the decimal sign and list separator of the interface language; "
                    "headers in that language."),
        "custom": tr("Only the columns you choose, in your order (Columns…), every value in its own cell; opens "
                     "directly in Excel like the Excel format. The choice is kept for every project."),
    }.get(profile, "")


def excel_format(language: str) -> tuple[str, str]:
    """(decimal sign, list separator) Excel expects for the interface language."""
    return (",", ";") if language in DECIMAL_COMMA else (".", ",")


def band_edges(row: CutlistRow) -> tuple[bool, bool, bool, bool]:
    """Banded edges L1, L2 (along the length; L1 is the front/visible edge) and W1, W2 (the ends)."""
    return row.band_length >= 1, row.band_length >= 2, row.band_width >= 1, row.band_width >= 2


def edges_text(row: CutlistRow) -> str:
    return " ".join(name for name, banded in zip(EDGE_NAMES, band_edges(row)) if banded)


def banded(row: CutlistRow) -> bool:
    return bool(row.band_thickness) and (row.band_length > 0 or row.band_width > 0 or any(row.outline_bands))


def band_code(row: CutlistRow, bands: Iterable[Any] = ()) -> str:
    """The code of the edge band a banded part gets: its own, else the default band of its thickness in ``bands``
    (the catalogue's); "" for a part without bands."""
    if not banded(row):
        return ""
    from mobilya.services.edge_bands import for_part
    band = for_part(bands, row.band_code, row.band_thickness) if bands else None
    return band.code if band is not None else row.band_code


def outline_text(row: CutlistRow, size: Any = None) -> str:
    """The corners of a board cut to a shape, "length/width" each, in order round it ("" for a rectangle)."""
    size = size or _size
    return " ".join(f"{size(u)}/{size(v)}" for u, v in row.outline)


def edge_lengths_text(row: CutlistRow, size: Any = None) -> str:
    """The true length of every edge of a board cut to a shape, in the order of its corners; a banded one with *."""
    size = size or _size
    points = list(row.outline)
    flags = tuple(row.outline_bands)
    found = []
    for index, (u0, v0) in enumerate(points):
        u1, v1 = points[(index + 1) % len(points)]
        length = round(((u1 - u0) ** 2 + (v1 - v0) ** 2) ** 0.5, 1)
        found.append(size(length) + ("*" if index < len(flags) and flags[index] else ""))
    return " ".join(found)


def _localized(value: float, decimal: str) -> str:
    return _number(round(value, 3)).replace(".", decimal)


def _size(value: float) -> str:
    """Stage F: a part size of the people's lists in the unit chosen (decimal inches; mm unchanged)."""
    return _number(units.number(value))


def _generic_rows(rows: list[CutlistRow], bands: Iterable[Any] = ()) -> list[dict[str, Any]]:
    data_rows = []
    for row in rows:
        data = {key: value for key, value in asdict(row).items() if key in FIELDS}
        data["band_code"] = band_code(row, bands)
        data["outline"], data["edge_lengths"] = outline_text(row), edge_lengths_text(row)
        for field in ("length", "width"):
            data[field] = _size(data[field])
        data["thickness"] = _number(data["thickness"])
        data["grain"] = GRAIN_TEXT()[row.grain]
        data["cut_length"], data["cut_width"] = _size(row.cut_length), _size(row.cut_width)
        data["supplier"] = supplier(row.material)
        if units.imperial():
            data["length_unit"] = "in"          # stage F: the board thickness stays mm
        data_rows.append(data)
    return data_rows


def _optimizer_rows(rows: list[CutlistRow], catalog: Any = None) -> list[dict[str, Any]]:
    """With a ``catalog``, a part on board without a decor direction may turn (as Freeniture's nesting lets it)."""
    data_rows = []
    for row in rows:
        band = _number(row.band_thickness) if row.band_thickness else ""
        edges = [band if banded else "" for banded in band_edges(row)]
        grain = row.grain
        if grain and catalog is not None and not catalog.sheet_for(row.material, row.thickness).grain:
            grain = ""
        data_rows.append(dict(zip(OPTIMIZER_FIELDS, (
            _number(row.cut_length), _number(row.cut_width), row.quantity, row.material, _number(row.thickness),
            row.part_id or row.part_name, {"length": "L", "width": "W"}.get(grain, ""), 0 if grain else 1,
            *edges, row.part_name, row.cabinet, band_code(row, catalog.edge_bands if catalog else ())))))
    return data_rows


def excel_headers() -> tuple[str, ...]:
    if units.imperial():            # stage F: the lengths in inches say so; thicknesses stay mm
        inch = " (in)"
        return (tr("Part ID"), tr("Part"), tr("Cabinet"), tr("Qty"), tr("cut|Length") + inch, tr("cut|Width") + inch,
                tr("Thickness") + " (mm)", tr("Material"), tr("Cut length") + inch, tr("Cut width") + inch,
                tr("Grain"), tr("Edge bands"), tr("Band thickness") + " (mm)", tr("Holes"), tr("Edge band code"),
                tr("Shape corners") + inch, tr("Edge lengths") + inch, tr("Edge profiles"),
                tr("Supplier's name"))
    return (tr("Part ID"), tr("Part"), tr("Cabinet"), tr("Qty"), tr("cut|Length"), tr("cut|Width"), tr("Thickness"),
            tr("Material"), tr("Cut length"), tr("Cut width"), tr("Grain"), tr("Edge bands"), tr("Band thickness"),
            tr("Holes"), tr("Edge band code"), tr("Shape corners"), tr("Edge lengths"), tr("Edge profiles"),
            tr("Supplier's name"))


def _excel_rows(rows: list[CutlistRow], decimal: str, bands: Iterable[Any] = ()) -> list[dict[str, Any]]:
    headers = excel_headers()
    data_rows = []
    for row in rows:
        size = units.number

        def local(value: float) -> str:
            return _localized(size(value), decimal)

        values = (row.part_id, row.part_name, row.cabinet, row.quantity, _localized(size(row.length), decimal),
                  _localized(size(row.width), decimal), _localized(row.thickness, decimal), shown(row.material),
                  _localized(size(row.cut_length), decimal), _localized(size(row.cut_width), decimal),
                  GRAIN_TEXT()[row.grain],
                  edges_text(row), _localized(row.band_thickness, decimal) if row.band_thickness else "", row.holes,
                  band_code(row, bands), outline_text(row, local) or (row.shape if row.shape_key else ""),
                  edge_lengths_text(row, local), row.profiles, supplier(row.material))
        data_rows.append(dict(zip(headers, values)))
    return data_rows


# ---------------------------------------------------------------- the user's own columns (November 2026)
@dataclass(frozen=True)
class Column:
    """A column the user may put in the "My columns" list: ``kind`` says how its value is written ("size": a part
    size in mm or inches, "mm": always mm, "number": a decimal, "count", "text")."""
    key: str
    title: str
    kind: str = "text"
    tip: str = ""


COLUMNS = (
    Column("part_id", "Part ID", tip="The production ID on the label, e.g. M1-D3-07"),
    Column("part_name", "Part"),
    Column("cabinet", "Cabinet"),
    Column("quantity", "Qty", "count"),
    Column("cut_length", "Cut length", "size", "The saw size: the finished length less the bands at its ends "
           "(plus the edge bander's pre-milling)"),
    Column("cut_width", "Cut width", "size", "The saw size: the finished width less the bands on its long edges "
           "(plus the edge bander's pre-milling)"),
    Column("length", "Finished length", "size", "With the edge bands"),
    Column("width", "Finished width", "size", "With the edge bands"),
    Column("thickness", "Thickness", "mm"),
    Column("material", "Material"),
    Column("grain", "Grain"),
    Column("can_rotate", "May be rotated", tip="Yes when the part has no grain direction (or its board has no decor "
                                               "direction)"),
    Column("edges", "Edge bands", tip="The banded edges, e.g. L1 W1 W2"),
    Column("band_l1", "Band L1", "mm", "The band's thickness on the first long (front) edge; empty = no band"),
    Column("band_l2", "Band L2", "mm", "The band's thickness on the second long edge; empty = no band"),
    Column("band_w1", "Band W1", "mm", "The band's thickness on the first short edge; empty = no band"),
    Column("band_w2", "Band W2", "mm", "The band's thickness on the second short edge; empty = no band"),
    Column("band_thickness", "Band thickness", "mm"),
    Column("band_code", "Edge band code"),
    Column("band_metres", "Edge band (m)", "number", "Metres of band on all the pieces of the row"),
    Column("area", "Area (m²)", "number", "The finished area of all the pieces of the row"),
    Column("holes", "Holes", "count"),
    Column("outline", "Shape corners", "size", "For a board cut to a shape: its corners, length/width each"),
    Column("edge_lengths", "Edge lengths", "size", "For a board cut to a shape: the true length of every edge"),
    Column("profiles", "Edge profiles"),
    Column("supplier", "Supplier's name", tip="For a decor colour: the makers' decors it is (maker, line and code), "
                                              "for the sheet order"),
)
COLUMN_KEYS = tuple(column.key for column in COLUMNS)
DEFAULT_COLUMNS = ("part_id", "part_name", "cabinet", "quantity", "cut_length", "cut_width", "thickness", "material",
                   "grain", "edges")


def column_of(key: str) -> Column:
    return next(column for column in COLUMNS if column.key == key)


def clean_columns(keys: Iterable[str] | None) -> tuple[str, ...]:
    """The known keys of ``keys``, each once, in their order; none left (or none given) gives the defaults."""
    found: list[str] = []
    for key in keys or ():
        if isinstance(key, str) and key in COLUMN_KEYS and key not in found:
            found.append(key)
    return tuple(found) or DEFAULT_COLUMNS


def column_title(key: str) -> str:
    """The column's header in the interface language; a size in inches says so (thicknesses stay mm)."""
    column = column_of(key)
    title = tr(column.title)
    if column.kind == "size" and units.imperial():
        return title + " (in)"
    if column.kind == "mm" and units.imperial():
        return title + " (mm)"
    return title


def custom_headers(keys: Iterable[str] | None) -> tuple[str, ...]:
    return tuple(column_title(key) for key in clean_columns(keys))


def _custom_rows(rows: list[CutlistRow], keys: tuple[str, ...], decimal: str, catalog: Any = None
                 ) -> list[dict[str, Any]]:
    bands = list(getattr(catalog, "edge_bands", ()) or ())
    headers = custom_headers(keys)

    def size(value: float) -> str:
        return _localized(units.number(value), decimal)

    def plain(value: float) -> str:
        return _localized(value, decimal)

    data_rows = []
    for row in rows:
        grain = row.grain
        if grain and catalog is not None and not catalog.sheet_for(row.material, row.thickness).grain:
            grain = ""
        edges = band_edges(row)
        band = plain(row.band_thickness) if banded(row) else ""
        values = {
            "part_id": row.part_id, "part_name": row.part_name, "cabinet": row.cabinet, "quantity": row.quantity,
            "cut_length": size(row.cut_length), "cut_width": size(row.cut_width),
            "length": size(row.length), "width": size(row.width), "thickness": plain(row.thickness),
            "material": shown(row.material), "grain": GRAIN_TEXT()[row.grain],
            "can_rotate": tr("button|No") if grain else tr("Yes"), "edges": edges_text(row),
            "band_l1": band if edges[0] else "", "band_l2": band if edges[1] else "",
            "band_w1": band if edges[2] else "", "band_w2": band if edges[3] else "",
            "band_thickness": band, "band_code": band_code(row, bands),
            "band_metres": _localized(round(row.band_meters, 2), decimal) if row.band_meters else "",
            "area": _localized(round(row.area_m2, 3), decimal), "holes": row.holes or "",
            "outline": outline_text(row, size) or (row.shape if row.shape_key else ""),
            "edge_lengths": edge_lengths_text(row, size), "profiles": row.profiles,
            "supplier": supplier(row.material),
        }
        data_rows.append(dict(zip(headers, (values[key] for key in keys))))
    return data_rows


def _check_csv_target(target: Path) -> None:
    if not target.is_absolute() or target.suffix.lower() != ".csv":
        raise FurnitureError(tr("An absolute .csv output path is required."))
    target.parent.mkdir(parents=True, exist_ok=True)


FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
_PLAIN_NUMBER = re.compile(r"[+-]?\d+(?:[.,]\d+)*")


def formula_safe(value: Any) -> Any:
    """Quality round (P2): a text cell a spreadsheet would run as a formula (``=HYPERLINK(...)`` typed as a cabinet
    name) starts with an apostrophe, so Excel and LibreOffice show it as text. Numbers are left as they are."""
    if isinstance(value, str) and value.startswith(FORMULA_START) and not _PLAIN_NUMBER.fullmatch(value):
        return "'" + value
    return value


def write_csv(target: Path, headers: tuple[str, ...], rows: list[dict[str, Any]], delimiter: str = ";",
              encoding: str = "utf-8-sig", spreadsheet: bool = True) -> str:
    """Write a CSV file exclusively. ``spreadsheet`` (the files people open in Excel or LibreOffice) guards text
    cells against formulas; the optimiser file, read by programs, is written as it is."""
    if spreadsheet:
        rows = [{key: formula_safe(value) for key, value in row.items()} for row in rows]
    try:
        # Exclusive creation prevents accidental overwrite, including file races.
        with target.open("x", encoding=encoding, newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=headers, delimiter=delimiter)
            writer.writeheader()
            writer.writerows(rows)
    except FileExistsError as exc:
        raise FurnitureError(tr("The CSV file already exists; choose another name.")) from exc
    return str(target)


def export_csv(rows: list[CutlistRow], target: Path, profile: str = "generic", language: str = "",
               catalog: Any = None, columns: Iterable[str] | None = None) -> str:
    """Write the cut list in one of the PROFILES; an existing file is never overwritten.

    ``catalog`` (optional) tells the optimiser profile which boards have a grain: without one every
    part with a grain direction is locked against rotation; its edge bands give a part on the default band that
    band's code. ``columns`` are the keys of COLUMNS the "custom" profile writes, in their order (none: the
    defaults).
    """
    if profile not in PROFILES:
        raise FurnitureError(tr("Unknown CSV profile."))
    _check_csv_target(target)
    bands = list(getattr(catalog, "edge_bands", ()) or ())
    if profile == "optimizer":
        return write_csv(target, OPTIMIZER_FIELDS, _optimizer_rows(rows, catalog), ",", "utf-8", spreadsheet=False)
    if profile == "excel":
        from mobilya.i18n import language as active
        decimal, separator = excel_format(language or active())
        return write_csv(target, excel_headers(), _excel_rows(rows, decimal, bands), separator)
    if profile == "custom":
        from mobilya.i18n import language as active
        decimal, separator = excel_format(language or active())
        keys = clean_columns(columns)
        return write_csv(target, custom_headers(keys), _custom_rows(rows, keys, decimal, catalog), separator)
    return write_csv(target, FIELDS + (("length_unit",) if units.imperial() else ()), _generic_rows(rows, bands))


# ---------------------------------------------------------------- edge-banding list (stage E1)
BAND_FIELDS = ("part_id", "part_name", "cabinet", "quantity", "material", "length", "width", "edges",
               "band_type", "band_thickness", "band_m", "band_code", "band_name")
BAND_ALLOWANCE = 0.10      # trimming the band at the ends, as in the cost estimate


def band_type(thickness: float) -> str:
    return f"PVC {thickness:g} mm"


@dataclass(frozen=True)
class BandRow:
    part_id: str
    part_name: str
    cabinet: str
    quantity: int
    material: str
    length: float
    width: float
    edges: str               # "L1 W1 W2"
    thickness: float
    metres: float
    code: str = ""           # December 2026: which band of the workshop's list it is (its code and its name)
    name: str = ""

    @property
    def band_type(self) -> str:
        return band_type(self.thickness)

    @property
    def text(self) -> str:
        """"PVC 2 mm Antrasit": what the operator puts on the machine."""
        return _band_text(self)


@dataclass(frozen=True)
class BandTotal:
    thickness: float
    material: str            # the boards it goes on
    metres: float
    edges: int
    code: str = ""
    name: str = ""

    @property
    def text(self) -> str:
        return _band_text(self)

    @property
    def band_type(self) -> str:
        return band_type(self.thickness)

    @property
    def to_order(self) -> float:
        return round(self.metres * (1 + BAND_ALLOWANCE), 2)


def _band_text(row: Any) -> str:
    from mobilya.domain.material_names import shown
    return " ".join(part for part in (band_type(row.thickness), shown(row.name) if row.name else "") if part)


def _band_of(row: CutlistRow, bands: Iterable[Any]) -> tuple[str, str]:
    """(code, name) of the band a banded part gets, from the workshop's list (as in the cost and the 3D view)."""
    from mobilya.services.edge_bands import for_part
    band = for_part(bands, row.band_code, row.band_thickness) if bands else None
    return (band.code, band.name) if band is not None else (row.band_code, "")


def band_rows(rows: Iterable[CutlistRow], bands: Iterable[Any] = ()) -> list[BandRow]:
    """One row per banded part (or group of identical parts); ``bands`` (the catalogue's) name the band."""
    bands = list(bands)
    return [BandRow(row.part_id, row.part_name, row.cabinet, row.quantity, row.material, row.length, row.width,
                    edges_text(row), row.band_thickness, round(row.band_meters, 3), *_band_of(row, bands))
            for row in rows if row.band_meters]


def band_summary(rows: Iterable[CutlistRow], bands: Iterable[Any] = ()) -> list[BandTotal]:
    """Metres and banded edges per band and board material (two bands of one thickness apart)."""
    bands = list(bands)
    totals: dict[tuple, list[float]] = {}
    for row in rows:
        if row.band_meters:
            values = totals.setdefault((row.band_thickness, row.material, *_band_of(row, bands)), [0.0, 0])
            values[0] += row.band_meters
            values[1] += (sum(map(bool, row.outline_bands)) or row.band_length + row.band_width) * row.quantity
    ordered = sorted(totals.items(), key=lambda item: (-item[0][0], item[0][1].casefold(), item[0][3].casefold()))
    return [BandTotal(thickness, material, round(metres, 3), int(edges), code, name)
            for (thickness, material, code, name), (metres, edges) in ordered]


def export_band_csv(rows: Iterable[CutlistRow], target: Path, bands: Iterable[Any] = ()) -> str:
    """The edge-banding list (semicolon, decimal point, UTF-8 with BOM like the generic cut list)."""
    _check_csv_target(target)
    from mobilya.domain.material_names import shown
    banded = band_rows(rows, bands)
    if not banded:
        raise FurnitureError(tr("No part has an edge band."))
    data = [dict(zip(BAND_FIELDS, (r.part_id, r.part_name, r.cabinet, r.quantity, r.material, _number(r.length),
                                   _number(r.width), r.edges, r.band_type, _number(r.thickness),
                                   _number(r.metres), r.code, shown(r.name) if r.name else ""))) for r in banded]
    return write_csv(target, BAND_FIELDS, data)


def spec_rows(cabinet: Cabinet, label: str, unit_id: str = "") -> list[CutlistRow]:
    """Rows of a cabinet that is only in the form (not in FreeCAD yet), from the domain sizes."""
    model = {"label": label, "parameters": asdict(cabinet), "parts": [
        {"valid": True, "solid_count": 1, "thickness_axis": p.thickness_axis, "size_mm": list(p.size),
         "label": p.name, "role": p.role, "material": p.material} for p in cabinet.parts()]}
    return from_model(model, unit_id)


# Stage O2: rows made differently from the rule (a part exception) carry a mark in the panel's list and the report.
EXCEPTION_MARK = "✎"


def exception_marks(models: Iterable[dict[str, Any]], rows: Iterable[CutlistRow],
                    unit_of: dict[str, str] | None = None) -> set[str]:
    """Keys of the cut-list rows whose part has an applied part exception: their production IDs, and
    ``"<cabinet>|<role>"`` for rows without one. Empty when no cabinet has exceptions (nothing is marked).

    Quality round (N3): a cabinet is known by its unit ID (``unit_of``: cabinet name → ``M1-D3``), never by its label:
    two cabinets may have the same name, and only the one made differently is marked. Without unit IDs a label
    names its cabinet only when no other cabinet has it."""
    from mobilya.services.overrides import marked_roles
    models = list(models)
    labels = Counter(model.get("label", "") for model in models)
    keys: set[str] = set()
    for model in models:
        parameters = model.get("parameters") or {}
        if not parameters.get("overrides"):
            continue
        spec = Cabinet(**parameters)
        label, unit = model.get("label", ""), (unit_of or {}).get(model.get("name", ""), "")
        for role in marked_roles(spec, model.get("placement", {}).get("z", 0.0)):
            if unit:
                keys.add(production_id("", unit, part_code(role)))
            elif labels[label] == 1:
                keys.add(f"{label}|{role}")
    for row in rows:
        if f"{row.cabinet}|{row.role}" in keys and row.part_id:
            keys.add(row.part_id)
    return keys


def is_marked(row: CutlistRow, marks: set[str]) -> bool:
    """A row (also a grouped one) holds at least one part made differently from the rule."""
    if not marks:
        return False
    ids = [bit.strip() for bit in (row.part_id or "").split(",") if bit.strip()]
    return any(i in marks for i in ids) or f"{row.cabinet}|{row.role}" in marks
