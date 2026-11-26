"""Labour calibration (E+): the workshop's own measured times correct the time model, only when accepted.

The loop is plain and needs no project to be open at the end:

1. "Time sheet CSV" writes one row per operation of the current project: Freeniture's estimate of the
   work (``estimated_min``), the setup time (``setup_min``), the factor already in use and an empty
   ``measured_min`` column.
2. The workshop writes the real minutes of each operation, setup included, into ``measured_min``
   (in Excel or by hand; empty rows are skipped), for as many jobs as it likes.
3. "Measured times…" reads one or more filled sheets and suggests a factor per operation:
   ``(measured − setup) / (estimate ÷ factor in use)``, summed over every row, so earlier factors
   and several jobs mix correctly. A table shows the error before and after; the user ticks the
   factors to take over. Nothing changes without that.

CSV columns (semicolon or comma; decimal point or comma; header names in any case)::

    project;operation;operation_name;estimated_min;setup_min;factor;measured_min;note

``operation`` is one of cutting, banding, drilling, grooving, worktop, assembly, hardware, solid
(the Turkish names are accepted too); ``factor`` may be missing (1).

E++ per cabinet type and per material: the time sheet can also be written per cabinet
(``detail=True``: one row per cabinet, worktop group or solid-wood piece and operation, with its
``item``, ``kind`` and ``material``; ``setup_min`` is 0 there, ``measured_min`` is the work on that
item alone). From many such rows ``suggest`` also proposes a factor per type and per material of
an operation, on top of the operation's suggested factor: fitted alternately (type given material,
material given type) so that a type made mostly of one board does not take the board's factor;
only groups with at least ``MIN_RECORDS`` measured rows get one, and only accepted ones are used.
Pure Python.
"""
import csv
from dataclasses import dataclass, field
import io
import math
from pathlib import Path
from typing import Iterable

from mobilya.errors import FurnitureError
from mobilya.i18n import number, tr
from mobilya.services.labour import KINDS, OPERATIONS, LabourSettings, Work, _material_key, kind_name, operation_name

FIELDS = ("project", "operation", "operation_name", "estimated_min", "setup_min", "factor", "measured_min", "note")
# E++: the time sheet per cabinet (item, type and material before the operation).
FIELDS_DETAIL = ("project", "item", "kind", "kind_name", "material", "operation", "operation_name", "estimated_min",
                 "setup_min", "factor", "measured_min", "note")
FACTOR_RANGE = (0.2, 5.0)
MIN_RECORDS = 3                  # E++: measured rows a type or material needs for its own factor
FIT_ROUNDS = 25                  # alternating fits of the type and material factors
# Words a workshop may write instead of the keys (Turkish interface names and short forms).
ALIASES = {
    "ebatlama": "cutting", "kesim": "cutting", "bantlama": "banding", "bant": "banding", "delme": "drilling",
    "delik": "drilling", "kanal": "grooving", "kanal açma": "grooving", "tezgâh": "worktop", "tezgah": "worktop",
    "tezgâh kesimleri ve birleşimleri": "worktop", "tezgah kesimleri ve birleşimleri": "worktop",
    "tezgah kesikleri ve birleşimleri": "worktop", "montaj": "assembly", "aksesuar": "hardware",
    "aksesuar montajı": "hardware", "masif": "solid", "masif işleme": "solid", "masif ahşap işleme": "solid",
    # older interface words, still accepted in sheets filled in before the terminology change
    "hırdavat": "hardware", "hırdavat montajı": "hardware", "donanım": "hardware",
}


def sheet_headers() -> dict[str, str]:
    """Quality round (U12): the column names of the time sheet in the interface language (the master fills in
    "ölçülen_dk" in a Turkish session); the English keys are the names in English. Both are read back."""
    return {"project": tr("sheet|project"), "item": tr("sheet|item"), "kind": tr("sheet|kind"),
            "kind_name": tr("sheet|kind_name"), "material": tr("sheet|material"), "operation": tr("sheet|operation"),
            "operation_name": tr("sheet|operation_name"), "estimated_min": tr("sheet|estimated_min"),
            "setup_min": tr("sheet|setup_min"), "factor": tr("sheet|factor"), "measured_min": tr("sheet|measured_min"),
            "note": tr("sheet|note")}


def _header_keys() -> dict[str, str]:
    """Every name a column may have (the key, or its name in any language) → the key."""
    from mobilya.i18n import LANGUAGES, load_catalog
    names = {key: key for key in FIELDS_DETAIL}
    for code in LANGUAGES:
        catalog = load_catalog(code)
        for key in FIELDS_DETAIL:
            if catalog.get(f"sheet|{key}"):
                names[catalog[f"sheet|{key}"].casefold()] = key
    return names


def _round(value: float) -> str:
    """Minutes as the sheet's spreadsheet reads them: "12,5" in a Turkish session, "12.5" in English (both are read
    back)."""
    return number(value, ".1f")


def timesheet_rows(work: Iterable[Work], settings: LabourSettings, project: str,
                   detail: bool = False) -> list[dict[str, str]]:
    """One row per operation of the project: the estimate (factor applied), setup, factor, measured empty.

    E++ ``detail``: one row per work item (cabinet, worktops, solid-wood piece) and operation instead, with its
    type and material; the factor is the item's whole factor (operation × type × material), the setup 0."""
    if detail:
        rows = []
        for entry in work:
            if entry.minutes <= 0:
                continue
            factor = settings.factor(entry)
            rows.append({"project": project, "item": entry.item, "kind": entry.kind,
                         "kind_name": kind_name(entry.kind) if entry.kind else "", "material": entry.material,
                         "operation": entry.operation, "operation_name": operation_name(entry.operation),
                         "estimated_min": _round(entry.minutes * factor), "setup_min": _round(0.0),
                         "factor": number(round(factor, 4)), "measured_min": "", "note": ""})
        return rows
    totals: dict[str, float] = {}
    for entry in work:
        totals[entry.operation] = totals.get(entry.operation, 0.0) + entry.minutes
    rows = []
    for operation in OPERATIONS:
        if totals.get(operation, 0.0) <= 0:
            continue
        factor = settings.factors.get(operation, 1.0)
        rows.append({"project": project, "operation": operation, "operation_name": operation_name(operation),
                     "estimated_min": _round(totals[operation] * factor),
                     "setup_min": _round(settings.setup.get(operation, 0.0)), "factor": number(factor),
                     "measured_min": "", "note": ""})
    return rows


def write_timesheet(rows: list[dict[str, str]], target: Path) -> str:
    """Semicolon CSV (UTF-8 with BOM so Excel shows the Turkish letters); never overwrites."""
    if not target.is_absolute() or target.suffix.lower() != ".csv":
        raise FurnitureError(tr("An absolute .csv output path is required."))
    if not rows:
        raise FurnitureError(tr("There is no work to measure yet."))
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        names = sheet_headers()
        fields = FIELDS_DETAIL if "item" in rows[0] else FIELDS
        with target.open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=[names[key] for key in fields], delimiter=";")
            writer.writeheader()
            writer.writerows({names[key]: value for key, value in row.items()} for row in rows)
    except FileExistsError as exc:
        raise FurnitureError(tr("The CSV file already exists; choose another name.")) from exc
    return str(target)


@dataclass(frozen=True)
class Measurement:
    operation: str
    base: float              # the model's minutes without any factor
    setup: float
    measured: float          # setup included
    source: str = ""         # "file.csv:3"
    kind: str = ""           # E++: the item's cabinet type (KINDS), "" on a sheet per operation
    material: str = ""       # E++: the item's material
    item: str = ""


def _number(text: str) -> float | None:
    text = (text or "").strip().replace(" ", "")
    if not text:
        return None
    if "," in text and "." in text:          # 1.234,5 or 1,234.5
        text = text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") else text.replace(",", "")
    else:
        text = text.replace(",", ".")
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise ValueError(text)
    return value


def _kind(text: str) -> str:
    """A cabinet type as the sheet gives it: the key or its name (in the interface language or English)."""
    key = (text or "").strip()
    if key in KINDS:
        return key
    names = {kind_name(k).casefold(): k for k in KINDS}
    return names.get(key.casefold(), "")


def _operation(text: str) -> str | None:
    key = (text or "").strip().casefold()
    if key in OPERATIONS:
        return key
    return ALIASES.get(key)


def read_measurements(text: str, source: str = "") -> tuple[list[Measurement], list[str]]:
    """Rows with a measured time; (measurements, problems with their line numbers)."""
    text = text.lstrip("﻿")
    try:
        dialect = csv.Sniffer().sniff(text.splitlines()[0] if text else "", delimiters=";,\t")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ";"
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    known = _header_keys()
    headers = {known.get(name.strip().casefold(), name.strip().casefold()): name for name in (reader.fieldnames or [])}
    needed = ("operation", "estimated_min", "measured_min")
    missing = [name for name in needed if name not in headers]
    if missing:
        raise FurnitureError(tr("{source}: the columns {columns} are missing.", source=source or "CSV",
                                columns=", ".join(missing)))
    found, problems = [], []
    for line, row in enumerate(reader, 2):
        value = {name: (row.get(original) or "") for name, original in headers.items()}
        where = f"{source}:{line}" if source else str(line)
        try:
            measured = _number(value.get("measured_min", ""))
            if measured is None:
                continue
            operation = _operation(value.get("operation", ""))
            if operation is None:
                problems.append(tr("{where}: unknown operation '{name}'.", where=where, name=value.get("operation")))
                continue
            estimated = _number(value.get("estimated_min", "")) or 0.0
            setup = _number(value.get("setup_min", "")) or 0.0
            factor = _number(value.get("factor", "")) or 1.0
        except ValueError:
            problems.append(tr("{where}: a number could not be read.", where=where))
            continue
        if estimated <= 0:
            problems.append(tr("{where}: there is no estimate to compare with.", where=where))
            continue
        kind = _kind(value.get("kind", "")) or _kind(value.get("kind_name", ""))
        found.append(Measurement(operation, estimated / factor, setup, measured, where, kind,
                                 value.get("material", "").strip(), value.get("item", "").strip()))
    return found, problems


def read_files(paths: Iterable[Path]) -> tuple[list[Measurement], list[str]]:
    measurements, problems = [], []
    for path in paths:
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            text = Path(path).read_text(encoding="cp1254")        # an older Turkish Excel export
        except OSError as exc:
            raise FurnitureError(tr("The file could not be read.")) from exc
        found, issues = read_measurements(text, Path(path).name)
        measurements += found
        problems += issues
    return measurements, problems


@dataclass
class Suggestion:
    operation: str
    rows: int
    measured: float          # minutes, setup included
    before: float            # the estimate with the factor in use (setup included)
    factor_now: float
    factor: float            # suggested
    after: float             # the estimate with the suggested factor
    clamped: bool = False

    @property
    def error_before(self) -> float:
        return (self.before - self.measured) / self.measured * 100 if self.measured else 0.0

    @property
    def error_after(self) -> float:
        return (self.after - self.measured) / self.measured * 100 if self.measured else 0.0


@dataclass
class GroupSuggestion:
    """E++: a factor for one cabinet type or one material of an operation, on top of the operation's factor."""
    operation: str
    dimension: str           # "kind" | "material"
    value: str               # the type's key, or the material as written in the sheet
    rows: int
    measured: float          # minutes, setup included
    before: float            # the estimate of these rows with the factors in use
    factor_now: float
    factor: float            # suggested
    after: float             # the estimate with the suggested operation factor and this group's (and the other's)
    clamped: bool = False

    @property
    def name(self) -> str:
        return kind_name(self.value) if self.dimension == "kind" else self.value

    @property
    def error_before(self) -> float:
        return (self.before - self.measured) / self.measured * 100 if self.measured else 0.0

    @property
    def error_after(self) -> float:
        return (self.after - self.measured) / self.measured * 100 if self.measured else 0.0


@dataclass
class Calibration:
    suggestions: list[Suggestion] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    groups: list[GroupSuggestion] = field(default_factory=list)          # E++
    measurements: list[Measurement] = field(default_factory=list)

    def total_error(self, after: bool) -> float:
        measured = sum(s.measured for s in self.suggestions)
        estimate = sum(s.after if after else s.before for s in self.suggestions)
        return abs(estimate - measured) / measured * 100 if measured else 0.0

    def error(self, settings: LabourSettings) -> float:
        """E++: how far ``settings`` estimate the measured rows one by one: Σ |estimate − measured| ÷ Σ measured, in %
        (a total can be right while every cabinet type is off; this cannot)."""
        measured = sum(m.measured for m in self.measurements)
        off = sum(abs(m.base * settings.factor(Work("", m.operation, 0.0, kind=m.kind, material=m.material))
                      + m.setup - m.measured) for m in self.measurements)
        return off / measured * 100 if measured else 0.0


def _clamp(value: float) -> tuple[float, bool]:
    factor = min(max(value, FACTOR_RANGE[0]), FACTOR_RANGE[1])
    return round(factor, 2), abs(value - factor) > 1e-9


def _groups(operation: str, items: list[Measurement], factor: float, settings: LabourSettings
            ) -> list[GroupSuggestion]:
    """E++: type and material factors of one operation (see the module docstring)."""
    counts_k: dict[str, int] = {}
    counts_m: dict[str, int] = {}
    names_m: dict[str, str] = {}
    for m in items:
        if m.kind:
            counts_k[m.kind] = counts_k.get(m.kind, 0) + 1
        if m.material:
            key = _material_key(m.material)
            counts_m[key] = counts_m.get(key, 0) + 1
            names_m.setdefault(key, m.material)
    kinds = {k for k, n in counts_k.items() if n >= MIN_RECORDS}
    materials = {k for k, n in counts_m.items() if n >= MIN_RECORDS}
    if len(counts_k) < 2:            # one type only: the operation's factor already says it
        kinds = set()
    if len(counts_m) < 2:
        materials = set()
    if not kinds and not materials:
        return []
    k_factor = {k: 1.0 for k in kinds}
    m_factor = {k: 1.0 for k in materials}

    def of(m: Measurement) -> tuple[float, float]:
        return k_factor.get(m.kind, 1.0), m_factor.get(_material_key(m.material), 1.0)
    for _ in range(FIT_ROUNDS):
        for kind in kinds:
            rows = [m for m in items if m.kind == kind]
            base = sum(m.base * factor * of(m)[1] for m in rows)
            k_factor[kind] = sum(m.measured - m.setup for m in rows) / base if base else 1.0
        for material in materials:
            rows = [m for m in items if _material_key(m.material) == material]
            base = sum(m.base * factor * of(m)[0] for m in rows)
            m_factor[material] = sum(m.measured - m.setup for m in rows) / base if base else 1.0
    clamped = {("kind", k): _clamp(v) for k, v in k_factor.items()} | {("material", k): _clamp(v)
                                                                         for k, v in m_factor.items()}
    k_factor = {k: clamped[("kind", k)][0] for k in kinds}
    m_factor = {k: clamped[("material", k)][0] for k in materials}
    result = []
    for (dimension, key), (value, was_clamped) in sorted(clamped.items()):
        rows = [m for m in items if (m.kind if dimension == "kind" else _material_key(m.material)) == key]
        now = (settings.kind_factors if dimension == "kind" else settings.material_factors).get(operation, {}).get(
            key, 1.0)
        if abs(value - 1.0) < 0.01 and abs(now - 1.0) < 1e-9:
            continue
        before = sum(m.base * settings.factor(Work("", operation, 0.0, kind=m.kind, material=m.material)) + m.setup
                     for m in rows)
        after = sum(m.base * factor * of(m)[0] * of(m)[1] + m.setup for m in rows)
        result.append(GroupSuggestion(operation, dimension, key if dimension == "kind" else names_m[key], len(rows),
                                      sum(m.measured for m in rows), before, now, value, after, was_clamped))
    return result


def suggest(measurements: Iterable[Measurement], settings: LabourSettings,
            problems: Iterable[str] = ()) -> Calibration:
    """One suggested factor per measured operation (see the module docstring)."""
    groups: dict[str, list[Measurement]] = {}
    for item in measurements:
        groups.setdefault(item.operation, []).append(item)
    calibration = Calibration(problems=list(problems))
    for operation in OPERATIONS:
        items = groups.get(operation)
        if not items:
            continue
        base = sum(m.base for m in items)
        setup = sum(m.setup for m in items)
        measured = sum(m.measured for m in items)
        raw = (measured - setup) / base if base else 1.0
        factor = min(max(raw, FACTOR_RANGE[0]), FACTOR_RANGE[1])
        now = settings.factors.get(operation, 1.0)
        calibration.suggestions.append(Suggestion(operation, len(items), measured, base * now + setup, now,
                                                  round(factor, 2), base * round(factor, 2) + setup,
                                                  clamped=abs(raw - factor) > 1e-9))
        calibration.groups += _groups(operation, items, round(factor, 2), settings)
    calibration.measurements = [m for items in groups.values() for m in items]
    return calibration


def apply(settings: LabourSettings, chosen: dict[str, float],
          groups: Iterable[GroupSuggestion] = ()) -> LabourSettings:
    """The settings with the accepted factors (only those; the others stay). E++ ``groups``: accepted type and
    material factors; a factor of 1 removes the group's own factor."""
    factors = dict(settings.factors)
    for operation, value in chosen.items():
        if operation in OPERATIONS and FACTOR_RANGE[0] <= value <= FACTOR_RANGE[1]:
            factors[operation] = float(value)
    kinds = {op: dict(values) for op, values in settings.kind_factors.items()}
    materials = {op: dict(values) for op, values in settings.material_factors.items()}
    for group in groups:
        if group.operation not in OPERATIONS or not FACTOR_RANGE[0] <= group.factor <= FACTOR_RANGE[1]:
            continue
        target = kinds if group.dimension == "kind" else materials
        key = group.value if group.dimension == "kind" else _material_key(group.value)
        if group.dimension == "kind" and key not in KINDS:
            continue
        values = target.setdefault(group.operation, {})
        if abs(group.factor - 1.0) < 1e-9:
            values.pop(key, None)
        else:
            values[key] = float(group.factor)
    kinds = {op: values for op, values in kinds.items() if values}
    materials = {op: values for op, values in materials.items() if values}
    return LabourSettings(dict(settings.rates), dict(settings.setup), dict(settings.quote), factors, kinds, materials)
