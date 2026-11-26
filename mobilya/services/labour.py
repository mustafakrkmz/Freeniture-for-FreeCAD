"""Workshop time and the customer quote (stage E4).

The time model counts what the workshop actually does, from the same lists as the outputs:

- cutting: sheets handled, cuts (two per part, four trim cuts per sheet) and the cut length;
- edge banding: banded edges and metres of band;
- drilling: holes and drilled faces (each face is one clamping);
- grooving: grooves and their length;
- worktops: sink/hob cut-outs and joints;
- assembly: per cabinet and per part; hardware fitting per piece of hardware (by kind);
- solid wood: per part (dimensioning, planing, sanding), per joint and per piece (glue-up).

Each operation has an hourly rate and a setup time (once per job) that the user sets; they are
stored with the local prices (``materials.local.json``). The quote adds overhead, margin and VAT
to material and labour. Every constant below is a starting value for the user to check.

E+ factors per operation and, E++, per cabinet type (``KINDS``: base, wall, tall, drawer unit,
corner, open, appliance, worktop, each solid-wood type) and per material, from the workshop's own
measured times (``labour_calibration``); they multiply the model's minutes of a work item and are
1 until the user accepts a suggestion. Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import dataclass, field
import math
from typing import Any, Iterable

from mobilya.domain.drilling import drilling_plan
from mobilya.i18n import tr

OPERATIONS = ("cutting", "banding", "drilling", "grooving", "worktop", "assembly", "hardware", "solid")

# Time model, minutes (starting values; see the module docstring).
SHEET_HANDLING = 3.0        # load a sheet, trim it, stack the parts
CUT_HANDLING = 0.5          # position the part and make one cut
SAW_FEED = 15.0             # m/min of saw cut
BAND_EDGE = 0.4             # feed one edge, trim the ends
BAND_FEED = 8.0             # m/min of edge band
HOLE_TIME = 0.05            # one hole (about 3 s on a boring machine or CNC)
FACE_TIME = 0.5             # clamp and position one drilled face
GROOVE_TIME = 1.0           # set up one groove
GROOVE_FEED = 4.0           # m/min of groove
WORKTOP_CUTOUT = 25.0       # mark, cut, seal one sink/hob cut-out
WORKTOP_JOINT = 30.0        # rout, bolt and seal one worktop joint
CABINET_ASSEMBLY = 20.0     # per cabinet: square, fix the back, adjust
PART_ASSEMBLY = 2.0         # per panel
HARDWARE_TIME = {           # minutes per piece by key prefix; the first match wins
    "hinge": 3.0, "slide": 8.0, "handle": 2.0, "knob": 1.5, "edge_profile": 4.0, "push_latch": 3.0,
    "leg": 1.0, "leveller": 1.0, "minifix": 0.5, "confirmat_7": 0.3, "dowel": 0.2, "corner_bracket": 2.0,
    "insert": 0.5, "worktop_joint_bolt": 3.0, "solid_figure8": 1.0, "solid_dowel": 0.3, "solid_glue": 0.0,
    "door_bumper": 0.2, "shelf_pin": 0.1, "rafix": 0.5, "hidden_support": 0.4,
    # October 2026: sliding doors (cut and fit each track, hang and adjust each door, press in a pull).
    "sliding_track": 15.0, "sliding_carrier": 6.0, "sliding_guide": 1.0, "sliding_stop": 1.0,
    "sliding_soft_close": 4.0, "sliding_brush": 2.0, "flush_pull": 2.0,
    # Interior fittings: fit a rail with its supports, a pull-out on its runners, a strut, a corner system.
    "rail_oval": 8.0, "rail_support": 1.0, "rail_middle": 3.0, "basket": 12.0, "trouser": 12.0, "runner_spacer": 1.0,
    "lift_strut": 10.0, "carousel": 30.0, "magic_corner": 45.0,
    "gola_l": 10.0, "gola_c": 10.0, "gola_cap": 0.5,
}
HARDWARE_DEFAULT = 0.1      # screws, caps, nails…
SOLID_PART = 20.0           # dimension, plane, sand one solid-wood part
SOLID_JOINT = 25.0          # cut and fit one joint (mortise and tenon, dowels, bridle)
SOLID_PIECE = 45.0          # glue-up and finish preparation of one piece

# What was counted, per operation (translated when shown; listed for the catalogue test).
WORK_TEMPLATES = ("{cuts} cuts, {metres} m", "{edges} edges, {metres} m", "{holes} holes on {faces} faces",
                  "{count} grooves, {metres} m", "{parts} parts", "{count} pieces", "{cutouts} cut-outs, {joints} joints",
                  "{parts} parts, {joints} joints", "{count} edge profiles, {metres} m")
DEFAULT_RATES = {"cutting": 600.0, "banding": 600.0, "drilling": 600.0, "grooving": 600.0, "worktop": 600.0,
                 "assembly": 500.0, "hardware": 500.0, "solid": 700.0}
DEFAULT_SETUP = {"cutting": 15.0, "banding": 10.0, "drilling": 10.0, "grooving": 10.0, "worktop": 10.0,
                 "assembly": 0.0, "hardware": 0.0, "solid": 30.0}
DEFAULT_QUOTE = {"overhead": 20.0, "margin": 25.0, "vat": 20.0, "validity": 15.0}
DEFAULT_FACTORS = {op: 1.0 for op in OPERATIONS}     # E+: the workshop's own calibration (labour_calibration)
# E++: what a work item is, for factors per cabinet type (solid-wood pieces: "solid_" + their type).
KINDS = ("base", "wall", "tall", "drawer", "corner", "open", "appliance", "worktop", "solid_table",
         "solid_coffee_table", "solid_bench", "solid_chair")
TALL_HEIGHT = 1500.0             # a standing cabinet at least this high is a tall unit
FACTOR_LIMITS = (0.2, 5.0)


def kind_name(key: str) -> str:
    """E++: the cabinet type of a work item, in the interface language."""
    return {"base": tr("Base cabinet"), "wall": tr("Wall cabinet"), "tall": tr("Tall unit"),
            "drawer": tr("Drawer unit"), "corner": tr("Corner unit"), "open": tr("Open unit"),
            "appliance": tr("Appliance unit"), "worktop": tr("Worktops"), "solid_table": tr("Table"),
            "solid_coffee_table": tr("Coffee table"), "solid_bench": tr("Bench"),
            "solid_chair": tr("Chair")}.get(key, key)


def cabinet_kind(spec: Any, elevation: float = 0.0) -> str:
    """E++: the type of a cabinet for the time factors: what changes how long it takes to make."""
    if getattr(spec, "corner_type", "none") != "none":
        return "corner"
    if getattr(spec, "unit_type", "cabinet") == "gap" or getattr(spec, "niche_heights", ()) \
            or getattr(spec, "appliance", ""):
        return "appliance"
    if elevation > 0:
        return "wall"
    if spec.height >= TALL_HEIGHT:
        return "tall"
    if spec.drawer_count and not spec.door_count:
        return "drawer"
    if not spec.door_count and not spec.drawer_count:
        return "open"
    return "base"


def _material_key(material: str) -> str:
    return " ".join((material or "").split()).casefold()


def operation_name(key: str) -> str:
    return {"cutting": tr("Cutting"), "banding": tr("Edge banding"), "drilling": tr("Drilling"),
            "grooving": tr("Grooving"), "worktop": tr("Worktop cut-outs and joints"), "assembly": tr("Assembly"),
            "hardware": tr("Hardware fitting"), "solid": tr("Solid-wood machining")}.get(key, key)


@dataclass
class LabourSettings:
    rates: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_RATES))      # currency per hour
    setup: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_SETUP))      # minutes per job
    quote: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_QUOTE))      # %, % , %, days
    factors: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_FACTORS))  # E+: × the model's minutes
    # E++: operation → {cabinet type: factor} and operation → {material: factor}, on top of the operation's factor.
    kind_factors: dict[str, dict[str, float]] = field(default_factory=dict)
    material_factors: dict[str, dict[str, float]] = field(default_factory=dict)

    def factor(self, work: "Work") -> float:
        """The factor of one work item: its operation's, times its type's and its material's (1 when none)."""
        return self.factors.get(work.operation, 1.0) * self.extra(work)

    def extra(self, work: "Work") -> float:
        """E++: the type and material factors of a work item (exactly 1.0 when none applies)."""
        value = 1.0
        if self.kind_factors:
            value *= self.kind_factors.get(work.operation, {}).get(work.kind, 1.0)
        if self.material_factors:
            value *= self.material_factors.get(work.operation, {}).get(_material_key(work.material), 1.0)
        return value

    @classmethod
    def from_json(cls, data: dict[str, Any] | None) -> "LabourSettings":
        data = data or {}

        def nested(values: Any, keys=None) -> dict[str, dict[str, float]]:
            result: dict[str, dict[str, float]] = {}
            for operation, inner in (values.items() if isinstance(values, dict) else ()):
                if operation not in OPERATIONS or not isinstance(inner, dict):
                    continue
                for key, value in inner.items():
                    if (keys is None or key in keys) and isinstance(value, (int, float)) and not isinstance(value, bool) \
                            and math.isfinite(value) and FACTOR_LIMITS[0] <= value <= FACTOR_LIMITS[1] and value != 1:
                        result.setdefault(operation, {})[key if keys else _material_key(str(key))] = float(value)
            return result

        def merged(defaults: dict[str, float], values: Any) -> dict[str, float]:
            result = dict(defaults)
            if isinstance(values, dict):
                for key, value in values.items():
                    if key in defaults and isinstance(value, (int, float)) and not isinstance(value, bool) \
                            and math.isfinite(value) and value >= 0:
                        result[key] = float(value)
            return result
        factors = {k: v for k, v in merged(DEFAULT_FACTORS, data.get("factors")).items()}
        factors = {k: (v if 0.2 <= v <= 5 else 1.0) for k, v in factors.items()}
        return cls(merged(DEFAULT_RATES, data.get("rates")), merged(DEFAULT_SETUP, data.get("setup")),
                   merged(DEFAULT_QUOTE, data.get("quote")), factors, nested(data.get("kind_factors"), KINDS),
                   nested(data.get("material_factors")))

    def to_json(self) -> dict[str, Any]:
        data = {"rates": dict(self.rates), "setup": dict(self.setup), "quote": dict(self.quote)}
        if any(value != 1.0 for value in self.factors.values()):
            data["factors"] = dict(self.factors)
        if self.kind_factors:          # E++: only once one is accepted
            data["kind_factors"] = {op: dict(values) for op, values in self.kind_factors.items()}
        if self.material_factors:
            data["material_factors"] = {op: dict(values) for op, values in self.material_factors.items()}
        return data


@dataclass(frozen=True)
class Work:
    """Time of one operation for one item (cabinet, worktops or solid-wood piece), minutes."""
    item: str
    operation: str
    minutes: float
    template: str = ""                       # what was counted: a tr() template …
    values: tuple[tuple[str, float], ...] = ()   # … and its numbers (summed over items)
    kind: str = ""                           # E++: the item's cabinet type (KINDS), for the calibration
    material: str = ""                       # E++: its main material (carcass board, worktop, wood species)

    @property
    def basis(self) -> str:
        return counted(self.template, dict(self.values))


def counted(template: str, values: dict[str, float]) -> str:
    if not template:
        return ""
    return tr(template, **{k: (f"{v:.1f}" if k == "metres" else f"{v:g}") for k, v in values.items()})


def summed_bases(work: Iterable[Work]) -> dict[str, str]:
    """What was counted per operation, the numbers added up over every item."""
    totals: dict[str, tuple[str, dict[str, float]]] = {}
    for entry in work:
        template, values = totals.setdefault(entry.operation, (entry.template, {}))
        for key, value in entry.values:
            values[key] = values.get(key, 0.0) + value
    return {op: counted(template, values) for op, (template, values) in totals.items()}


def _hardware_minutes(key: str) -> float:
    if "screw" in key or "nail" in key or key.endswith("_cap"):
        return HARDWARE_DEFAULT       # hinge_screw…, slide_screw…: not the hinge or the slide itself
    for prefix, minutes in HARDWARE_TIME.items():
        if key.startswith(prefix):
            return minutes
    return HARDWARE_DEFAULT


def cabinet_work(label: str, rows: list, spec: Any, elevation: float, hardware_items: Iterable,
                 sheets: float = 0.0, extra: tuple = ()) -> list[Work]:
    """The work of one cabinet; ``rows`` are its cut-list rows, ``sheets`` its share of the sheets."""
    parts = sum(r.quantity for r in rows)
    cut_metres = sum((r.length + r.width) * r.quantity for r in rows) / 1000
    cuts = 2 * parts
    work = [Work(label, "cutting", sheets * (SHEET_HANDLING + 4 * CUT_HANDLING) + cuts * CUT_HANDLING
                 + cut_metres / SAW_FEED, "{cuts} cuts, {metres} m", (("cuts", cuts), ("metres", cut_metres)))]
    edges = sum((r.band_length + r.band_width) * r.quantity for r in rows if r.band_meters)
    band = sum(r.band_meters for r in rows)
    if edges:
        work.append(Work(label, "banding", edges * BAND_EDGE + band / BAND_FEED,
                         "{edges} edges, {metres} m", (("edges", edges), ("metres", band))))
    plan = drilling_plan(spec, elevation, extra)      # stage BP3: ``extra`` = the bound parts' joints in it
    tagged = _tagged(cabinet_kind(spec, elevation), getattr(spec, "material", ""))
    holes = len(plan.holes)
    faces = sum(len(plan.face_views(role)) for role in plan.roles())
    if holes:
        work.append(Work(label, "drilling", holes * HOLE_TIME + faces * FACE_TIME,
                         "{holes} holes on {faces} faces", (("holes", holes), ("faces", faces))))
    if plan.grooves:
        metres = sum(g.length for g in plan.grooves) / 1000
        work.append(Work(label, "grooving", len(plan.grooves) * GROOVE_TIME + metres / GROOVE_FEED,
                         "{count} grooves, {metres} m", (("count", len(plan.grooves)), ("metres", metres))))
    if plan.profiles:                   # November 2026: chamfers, roundovers, coves: the same router, a profile cutter
        metres = sum(p.length for p in plan.profiles) / 1000
        work.append(Work(label, "grooving", len(plan.profiles) * GROOVE_TIME + metres / GROOVE_FEED,
                         "{count} edge profiles, {metres} m", (("count", len(plan.profiles)), ("metres", metres))))
    work.append(Work(label, "assembly", CABINET_ASSEMBLY + parts * PART_ASSEMBLY, "{parts} parts", (("parts", parts),)))
    items = list(hardware_items)
    pieces = sum(item.quantity for item in items)
    minutes = sum(_hardware_minutes(item.key) * item.quantity for item in items)
    if pieces:
        work.append(Work(label, "hardware", minutes, "{count} pieces", (("count", pieces),)))
    return tagged(work)


def _tagged(kind: str, material: str):
    """E++: the work items of one cabinet or piece, marked with its type and material."""
    from dataclasses import replace

    def mark(work: list[Work]) -> list[Work]:
        return [replace(entry, kind=kind, material=material) for entry in work]
    return mark


def worktop_work(label: str, rows: list, pieces: list, joints: list) -> list[Work]:
    if not rows:
        return []
    tagged = _tagged("worktop", rows[0].material)
    cut_metres = sum((r.length + r.width) * r.quantity for r in rows) / 1000
    work = [Work(label, "cutting", 2 * len(rows) * CUT_HANDLING + cut_metres / SAW_FEED,
                 "{cuts} cuts, {metres} m", (("cuts", 2 * len(rows)), ("metres", cut_metres)))]
    cutouts = sum(len(p.cutouts) for p in pieces)
    if cutouts or joints:
        work.append(Work(label, "worktop", cutouts * WORKTOP_CUTOUT + len(joints) * WORKTOP_JOINT,
                         "{cutouts} cut-outs, {joints} joints", (("cutouts", cutouts), ("joints", len(joints)))))
    return tagged(work)


def solid_work(label: str, spec: Any) -> list[Work]:
    """Machining of the piece and fitting its hardware (figure-8 fasteners, screws, dowels, glue)."""
    from mobilya.domain.solid.stock import solid_hardware
    parts = len(spec.parts())
    joints = len(spec.joints())
    work = [Work(label, "solid", parts * SOLID_PART + joints * SOLID_JOINT + SOLID_PIECE,
                 "{parts} parts, {joints} joints", (("parts", parts), ("joints", joints)))]
    items = solid_hardware(spec)
    pieces = sum(item.quantity for item in items)
    if pieces:
        work.append(Work(label, "hardware", sum(_hardware_minutes(item.key) * item.quantity for item in items),
                         "{count} pieces", (("count", pieces),)))
    return _tagged(f"solid_{getattr(spec, 'kind', 'table')}", getattr(spec, "species", ""))(work)


WORKTOP_ITEM = "WT"


def bound_work(analysis: Any) -> list[Work]:
    """Stage BP1: cutting, banding and fitting the boards of every bound part; stage BP3: drilling them and fitting
    the hardware of their joints."""
    from mobilya.services.bound import unit_ids
    from mobilya.services.bound_joints import items as joint_items
    models = {m.get("name", ""): m for m in analysis.bound}
    work: list[Work] = []
    area = sum(r.area_m2 for r in analysis.rows) or 1.0
    sheets = sum(analysis.nesting.sheet_counts().values())
    for name, unit in unit_ids(analysis.bound, analysis.project_code).items():
        rows = [r for r in analysis.rows if r.group == "bound" and r.part_id.startswith(unit + "-")]
        if not rows:
            continue
        share = sum(r.area_m2 for r in rows) / area * sheets
        parts = sum(r.quantity for r in rows)
        cut_metres = sum((r.length + r.width) * r.quantity for r in rows) / 1000
        items = [Work(unit, "cutting", share * (SHEET_HANDLING + 4 * CUT_HANDLING) + 2 * parts * CUT_HANDLING
                      + cut_metres / SAW_FEED, "{cuts} cuts, {metres} m", (("cuts", 2 * parts), ("metres", cut_metres)))]
        edges = sum((r.band_length + r.band_width) * r.quantity for r in rows if r.band_meters)
        band = sum(r.band_meters for r in rows)
        if edges:
            items.append(Work(unit, "banding", edges * BAND_EDGE + band / BAND_FEED, "{edges} edges, {metres} m",
                              (("edges", edges), ("metres", band))))
        holes = sum(r.holes * r.quantity for r in rows)
        if holes:
            items.append(Work(unit, "drilling", holes * HOLE_TIME + parts * FACE_TIME,
                              "{holes} holes on {faces} faces", (("holes", holes), ("faces", parts))))
        items.append(Work(unit, "assembly", parts * PART_ASSEMBLY, "{parts} parts", (("parts", parts),)))
        fittings = joint_items([models[name]]) if name in models else []
        pieces = sum(item.quantity for item in fittings)
        if pieces:
            items.append(Work(unit, "hardware", sum(_hardware_minutes(item.key) * item.quantity for item in fittings),
                              "{count} pieces", (("count", pieces),)))
        work += _tagged("bound", rows[0].material)(items)
    return work


def project_work(analysis: Any = None, solids: Iterable = ()) -> list[Work]:
    """The work of every cabinet, the worktops and every solid-wood piece (``SolidSheet``s).

    Items are keyed by their production unit (``M1-D3``, ``WT``, ``M1-S1``), never by label.
    """
    from mobilya.domain.drilling import model_extra
    from mobilya.domain.hardware import hardware
    from mobilya.domain.layout import spec_of, worktop_joints, worktop_pieces
    work: list[Work] = []
    if analysis is not None and analysis.models:
        area = sum(r.area_m2 for r in analysis.rows) or 1.0
        sheets = sum(analysis.nesting.sheet_counts().values())
        for model in analysis.models:
            unit = analysis.units.get(model.get("name", ""), model.get("name", ""))
            rows = [r for r in analysis.rows if r.part_id.startswith(unit + "-")]
            share = sum(r.area_m2 for r in rows) / area * sheets
            spec = spec_of(model)
            work += cabinet_work(unit, rows, spec, model.get("placement", {}).get("z", 0.0), hardware(spec), share,
                                 model_extra(model))
        pieces = worktop_pieces(analysis.models)
        work += worktop_work(WORKTOP_ITEM, [r for r in analysis.rows if r.group == "worktop"], pieces,
                             worktop_joints(pieces))
    if analysis is not None and getattr(analysis, "bound", None):        # stage BP1: bound parts
        work += bound_work(analysis)
    for sheet in solids:
        work += solid_work(sheet.code or sheet.label, sheet.spec)
    return work


def _shares(analysis: Any) -> tuple[dict, dict, dict, dict]:
    """(sheet cost and band cost of the estimate, board area and band metres of the rows) per material and
    thickness / band thickness: how the material cost is shared out among the items of a quote."""
    from mobilya.services.materials import _key
    sheet_cost: dict[tuple[str, float], float] = {}
    band_cost: dict[float, float] = {}
    for line in analysis.cost.lines:
        total = line.total if getattr(line, "included", True) else 0.0      # a line the user left out counts 0
        if line.key[:1] == ("sheet",):
            sheet_cost[_key(line.key[1], line.key[2])] = total
        elif line.key[:1] == ("band",):
            band_cost[float(line.key[1])] = total
    area: dict[tuple[str, float], float] = {}
    band: dict[float, float] = {}
    for row in analysis.rows:
        key = _key(row.material, row.thickness)
        area[key] = area.get(key, 0.0) + row.area_m2
        band[row.band_thickness] = band.get(row.band_thickness, 0.0) + row.band_meters
    return sheet_cost, band_cost, area, band


def item_description(spec: Any, elevation: float = 0.0, label: str = "") -> str:
    """Quality round (U14): a cabinet as a customer reads it on the quote: what it is (base, wall, tall … unless its
    name already says so), its size, the fronts (doors, drawers, their material), the shelves, the carcass board
    and the handle; not the number of boards. E.g. "Alt dolap · 600 × 820 × 560 mm · 1 kapak (Suntalam) · 2 raf ·
    gövde Suntalam 18 mm · Çubuk kulp"."""
    from mobilya import i18n, units
    from mobilya.domain.cabinet import handle_name
    bits = []
    kind = kind_name(cabinet_kind(spec, elevation))
    if not label.casefold().startswith(kind.casefold()):
        bits.append(kind)
    bits.append(tr("{size} mm", size=units.sizes((spec.width, spec.height, spec.depth))))
    fronts = []
    if spec.total_doors:
        fronts.append(tr("{count} sliding doors", count=spec.total_doors) if spec.sliding else
                      tr("{count} doors", count=spec.total_doors))
    if spec.total_drawers:
        fronts.append(tr("{count} drawers", count=spec.total_drawers))
    if fronts:
        bits.append(", ".join(fronts) + " " + tr("in {material}", material=spec.front_material))
    if not spec.is_gap:
        try:
            shelves = sum(spec.bay_shelf_count(bay) for bay in range(spec.bay_count))
        except (AttributeError, IndexError, TypeError, ValueError):
            shelves = 0
        if shelves:
            bits.append(tr("{count} shelves", count=shelves))
        bits.append(tr("carcass {material} {thickness} mm", material=spec.material,
                       thickness=i18n.number(spec.panel_thickness)))
    if fronts and spec.handle_type not in ("none", "push", "profile"):
        bits.append(handle_name(spec.handle_type))
    return " · ".join(bits)


def quote_company(prefs: Any) -> str:
    """Quality round (U14): the workshop's block at the head of a quote as plain text (name, then address, phone,
    tax office and number, one per line), from the company kept in the preferences (``services.company``)."""
    from mobilya.services.company import company_of
    return company_of(prefs).text()


def quote_items(analysis: Any, catalog: Any, solids: Iterable = (), waste: float = 0.25
                ) -> tuple[list[tuple[str, str, str, float]], float, int]:
    """((key, name, description, material cost) per item, total material, unpriced lines).

    Sheets are shared out by board area within each material and thickness, edge band by metres,
    hardware by each cabinet's (or solid-wood piece's) own list, solid wood by each piece's timber.
    """
    from mobilya.domain.hardware import hardware
    from mobilya.domain.layout import spec_of
    from mobilya.domain.solid.stock import solid_hardware, stock_rows, totals
    from mobilya.services.materials import _key
    items: list[tuple[str, str, str, float]] = []
    material = 0.0
    unpriced = 0
    if analysis is not None and analysis.models:
        cost = analysis.cost
        material += cost.total
        unpriced += len(cost.unpriced)
        sheet_cost, band_cost, area, band = _shares(analysis)

        def share(rows: list) -> float:
            value = 0.0
            for row in rows:
                key = _key(row.material, row.thickness)
                if area.get(key):
                    value += sheet_cost.get(key, 0.0) * row.area_m2 / area[key]
                if row.band_meters and band.get(row.band_thickness):
                    value += band_cost.get(row.band_thickness, 0.0) * row.band_meters / band[row.band_thickness]
            return value
        left_out = {line.key[1] for line in analysis.cost.lines
                    if line.key[:1] == ("hardware",) and not getattr(line, "included", True)}
        for model in analysis.models:
            unit = analysis.units.get(model.get("name", ""), model.get("name", ""))
            rows = [r for r in analysis.rows if r.part_id.startswith(unit + "-")]
            spec = spec_of(model)
            parts = share(rows) + sum((catalog.hardware_prices.get(item.key) or item.price) * item.quantity
                                      for item in hardware(spec) if item.key not in left_out)
            label = model.get("label", model.get("name", ""))
            items.append((unit, label, item_description(spec, model.get("placement", {}).get("z", 0.0), label),
                          parts))
        worktop_rows = [r for r in analysis.rows if r.group == "worktop"]
        if worktop_rows:
            bolts = sum(catalog.hardware_prices.get(h.key, 0.0) * h.quantity for h in analysis.hardware
                        if h.key == "worktop_joint_bolt" and h.key not in left_out)
            length = sum(r.length for r in worktop_rows) / 1000
            items.append((WORKTOP_ITEM, tr("Worktops"), tr("{count} boards, {metres} m", count=len(worktop_rows),
                                                            metres=f"{length:.2f}"), share(worktop_rows) + bolts))
    if analysis is not None and getattr(analysis, "bound", None):        # stage BP1: one line per bound part
        from mobilya.services.bound import unit_ids
        if not analysis.models:
            cost = analysis.cost
            material += cost.total
            unpriced += len(cost.unpriced)
            sheet_cost, band_cost, area, band = _shares(analysis)
        labels = {m.get("name", ""): m.get("label", "") for m in analysis.bound}
        for name, unit in unit_ids(analysis.bound, analysis.project_code).items():
            rows = [r for r in analysis.rows if r.group == "bound" and r.part_id.startswith(unit + "-")]
            if not rows:
                continue
            value = 0.0
            for row in rows:
                key = _key(row.material, row.thickness)
                if area.get(key):
                    value += sheet_cost.get(key, 0.0) * row.area_m2 / area[key]
                if row.band_meters and band.get(row.band_thickness):
                    value += band_cost.get(row.band_thickness, 0.0) * row.band_meters / band[row.band_thickness]
            items.append((unit, labels.get(name, unit), tr("{length} × {width} × {thickness} mm, {count} pieces",
                                                           length=f"{rows[0].length:g}", width=f"{rows[0].width:g}",
                                                           thickness=f"{rows[0].thickness:g}", count=len(rows)),
                          value))
    unpriced_hardware: set[str] = set()
    for sheet in solids:
        rows = stock_rows(sheet.spec, sheet.label, sheet.code)
        woods = getattr(sheet, "woods", None) or {sheet.spec.species: sheet.species}   # D+: parts' own woods
        timber = sum(t.cost for t in totals(rows, woods, waste))
        if not sheet.species.price:
            unpriced += 1
        fittings = 0.0
        for item in solid_hardware(sheet.spec):
            price = catalog.hardware_prices.get(item.key)
            if price:
                fittings += price * item.quantity
            else:
                unpriced_hardware.add(item.key)     # one line per item, as in the cabinets' cost estimate
        material += timber + fittings
        size = " × ".join(f"{v:g}" for v in sheet.spec.outer_size)
        items.append((sheet.code or sheet.label, sheet.label, tr("{size} mm, {species}", size=size,
                                                                   species=sheet.spec.species), timber + fittings))
    unpriced += len(unpriced_hardware)
    return items, material, unpriced


@dataclass(frozen=True)
class LabourLine:
    operation: str
    minutes: float           # work, without setup
    setup: float             # minutes, once per job
    rate: float              # per hour
    basis: str = ""

    @property
    def hours(self) -> float:
        return (self.minutes + self.setup) / 60

    @property
    def amount(self) -> float:
        return self.hours * self.rate


def labour_lines(work: Iterable[Work], settings: LabourSettings) -> list[LabourLine]:
    """One line per operation that occurs (setup counted once)."""
    totals: dict[str, float] = {}
    for item in work:              # E++: × the item's type and material factors (exactly 1.0 without them)
        totals[item.operation] = totals.get(item.operation, 0.0) + item.minutes * settings.extra(item)
    return [LabourLine(op, totals[op] * settings.factors.get(op, 1.0), settings.setup.get(op, 0.0),
                       settings.rates.get(op, 0.0))
            for op in OPERATIONS if op in totals and totals[op] > 0]


@dataclass(frozen=True)
class QuoteItem:
    name: str
    description: str
    material: float
    labour: float
    price: float = 0.0       # net price with overhead and margin


@dataclass
class Quote:
    items: list[QuoteItem]
    material: float
    labour: float
    overhead_rate: float
    margin_rate: float
    vat_rate: float
    currency: str
    unpriced: int = 0        # material items without a price (the quote is too low then)

    @property
    def cost(self) -> float:
        return self.material + self.labour

    @property
    def overhead(self) -> float:
        return self.cost * self.overhead_rate / 100

    @property
    def margin(self) -> float:
        return (self.cost + self.overhead) * self.margin_rate / 100

    @property
    def net(self) -> float:
        return self.cost + self.overhead + self.margin

    @property
    def vat(self) -> float:
        return self.net * self.vat_rate / 100

    @property
    def total(self) -> float:
        return self.net + self.vat


def build_quote(items: list[tuple[str, str, str, float]], work: list[Work], settings: LabourSettings,
                material: float, currency: str, unpriced: int = 0) -> Quote:
    """``items``: (key, name, description, material cost); labour comes from ``work`` by item key.

    Setup times are shared out by each item's share of the work, so the item prices add up to the net total.
    """
    lines = labour_lines(work, settings)
    labour = sum(line.amount for line in lines)
    by_item: dict[str, float] = {}
    for entry in work:
        by_item[entry.item] = by_item.get(entry.item, 0.0) + entry.minutes * settings.extra(entry) \
            * settings.factors.get(entry.operation, 1.0) / 60 * settings.rates.get(entry.operation, 0)
    direct = sum(by_item.values()) or 1.0
    quote = Quote([], material, labour, settings.quote["overhead"], settings.quote["margin"], settings.quote["vat"],
                  currency, unpriced)
    item_material = sum(cost for *_, cost in items)
    factor = (1 + quote.overhead_rate / 100) * (1 + quote.margin_rate / 100)
    for key, name, description, cost in items:
        # Material not attributed to an item (e.g. rounding of shared sheets) follows the item's share.
        share_material = cost + (material - item_material) * (cost / item_material if item_material else 0)
        share_labour = labour * by_item.get(key, 0.0) / direct
        quote.items.append(QuoteItem(name, description, share_material, share_labour,
                                     (share_material + share_labour) * factor))
    return quote
