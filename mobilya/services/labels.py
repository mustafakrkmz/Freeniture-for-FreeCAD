"""Part labels (stage E2): sheet layouts, the text on each label and which parts get one.

A layout is a page with a grid of equal labels (A4 sheets) or one label per page (roll printers).
The presets are common A4 sheets and roll sizes; ``custom_layout`` derives the label size from
rows, columns, margins and gaps. Each produced piece gets its own label (four equal legs → four
labels with four IDs). Pure Python: the PDF is painted by ``ui/labels_pdf.py``.

E++ free placement: a design may place every field in its own box (``LabelDesign.free``, boxes
in millimetres from the label's top-left corner, drawn on a label of ``LabelDesign.size`` and
scaled with any other label size). ``auto_boxes`` gives the boxes of the automatic layout, so
switching to free placement first paints the same label; ``snap`` rounds to the editor's grid
and ``design_warnings`` tells what would print badly (a barcode or QR code too small to scan,
fields overlapping). The automatic layout stays the default and paints the E2 label.
"""
from dataclasses import dataclass, field, replace
import itertools
import math
from typing import Any, Iterable

from mobilya import i18n
from mobilya import units
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.cutlist import CutlistRow, band_code, band_edges

A4 = (210.0, 297.0)
MIN_LABEL = (25.0, 15.0)      # smaller labels cannot hold a readable QR code and text


@dataclass(frozen=True)
class LabelLayout:
    key: str
    page: tuple[float, float]          # mm, portrait
    columns: int
    rows: int
    label: tuple[float, float]         # width × height, mm
    origin: tuple[float, float]        # left, top margin of the first label, mm
    pitch: tuple[float, float]         # distance between label origins (label + gap), mm
    roll: bool = False

    @property
    def per_page(self) -> int:
        return self.columns * self.rows

    def position(self, index: int) -> tuple[float, float]:
        """Top-left corner (mm) of the label at ``index`` on its page (row by row)."""
        index %= self.per_page
        row, column = divmod(index, self.columns)
        return self.origin[0] + column * self.pitch[0], self.origin[1] + row * self.pitch[1]

    @property
    def title(self) -> str:
        width, height = self.label
        if self.roll:
            return tr("Roll label {width} × {height} mm", width=f"{width:g}", height=f"{height:g}")
        return tr("A4 sheet {columns} × {rows} ({width} × {height} mm)", columns=self.columns, rows=self.rows,
                  width=f"{width:g}", height=f"{height:g}")

    def check(self) -> None:
        width, height = self.label
        if width < MIN_LABEL[0] or height < MIN_LABEL[1]:
            raise FurnitureError(tr("Labels must be at least {width} × {height} mm.", width=f"{MIN_LABEL[0]:g}",
                                    height=f"{MIN_LABEL[1]:g}"))
        right = self.origin[0] + (self.columns - 1) * self.pitch[0] + width
        bottom = self.origin[1] + (self.rows - 1) * self.pitch[1] + height
        if self.origin[0] < 0 or self.origin[1] < 0 or right > self.page[0] + 0.01 or bottom > self.page[1] + 0.01:
            raise FurnitureError(tr("The labels do not fit on the page; reduce the margins, gaps or the number of "
                                    "rows/columns."))


def _sheet(key: str, columns: int, rows: int, width: float, height: float, left: float, top: float,
           gap_x: float = 0.0, gap_y: float = 0.0) -> LabelLayout:
    return LabelLayout(key, A4, columns, rows, (width, height), (left, top), (width + gap_x, height + gap_y))


def _roll(key: str, width: float, height: float) -> LabelLayout:
    return LabelLayout(key, (width, height), 1, 1, (width, height), (0.0, 0.0), (width, height), roll=True)


# Common A4 label sheets (check the label maker's data sheet; use "custom" for anything else).
LAYOUTS = {
    "a4_3x8": _sheet("a4_3x8", 3, 8, 70.0, 37.0, 0.0, 0.5),               # 24 labels, no side margin
    "a4_2x7": _sheet("a4_2x7", 2, 7, 99.1, 38.1, 4.65, 15.15, 2.5),       # 14 labels
    "a4_3x7": _sheet("a4_3x7", 3, 7, 63.5, 38.1, 7.25, 15.15, 2.54),      # 21 labels
    "roll_100x50": _roll("roll_100x50", 100.0, 50.0),
    "roll_80x40": _roll("roll_80x40", 80.0, 40.0),
}
DEFAULT_LAYOUT = "a4_3x7"


def custom_layout(columns: int, rows: int, margin_left: float, margin_top: float, margin_right: float,
                  margin_bottom: float, gap_x: float = 0.0, gap_y: float = 0.0) -> LabelLayout:
    """An A4 sheet: the label size follows from the grid, margins and gaps."""
    if not (1 <= columns <= 10 and 1 <= rows <= 20):
        raise FurnitureError(tr("A label sheet has 1–10 columns and 1–20 rows."))
    values = (margin_left, margin_top, margin_right, margin_bottom, gap_x, gap_y)
    if any(not math.isfinite(v) or v < 0 for v in values):
        raise FurnitureError(tr("Margins and gaps must be zero or positive."))
    width = (A4[0] - margin_left - margin_right - (columns - 1) * gap_x) / columns
    height = (A4[1] - margin_top - margin_bottom - (rows - 1) * gap_y) / rows
    layout = _sheet("custom", columns, rows, round(width, 2), round(height, 2), margin_left, margin_top, gap_x, gap_y)
    layout.check()
    return layout


@dataclass(frozen=True)
class Label:
    part_id: str
    name: str
    unit: str                          # cabinet or solid-wood piece label
    project: str
    size: tuple[float, float, float]   # finished length × width × thickness, mm
    material: str
    edges: tuple[bool, bool, bool, bool] = (False, False, False, False)   # L1, L2, W1, W2
    band_thickness: float = 0.0
    grain: str = ""                    # "length" | "width" | ""
    holes: int = 0
    note: str = ""
    outline: tuple = ()                # stage BP4: a shaped board's outline (length × width) and its banded edges
    outline_bands: tuple = ()
    band_code: str = ""                # the code of its edge band ("" without bands)

    @property
    def size_text(self) -> str:
        if units.imperial():            # stage F: length and width in inches, the board thickness in mm
            return f"{units.size(self.size[0])} × {units.size(self.size[1])} × {i18n.number(self.size[2])} mm"
        return " × ".join(i18n.number(v) for v in self.size)

    @property
    def qr_text(self) -> str:
        """What the QR code holds: the ID and the project, separated by a semicolon."""
        return f"{self.part_id};{self.project}" if self.project else self.part_id

    @property
    def material_text(self) -> str:
        text = f"{self.material} {i18n.number(self.size[2])} mm"
        return f"{text} · {tr('band')} {self.band_code}" if self.band_code else text


def _ids(row_ids: str, quantity: int) -> list[str]:
    ids = [bit.strip() for bit in row_ids.split(",") if bit.strip()]
    return ids if len(ids) == quantity else (ids[:1] or [""]) * quantity


def cabinet_labels(rows: Iterable[CutlistRow], project: str, bands: Iterable[Any] = ()) -> list[Label]:
    """One label per piece of the cut list (grouped rows are expanded again); ``bands``: the catalogue's edge bands,
    so a part on the default band shows that band's code."""
    labels = []
    bands = list(bands)
    for row in rows:
        for part_id in _ids(row.part_id, row.quantity):
            labels.append(Label(part_id, row.part_name, row.cabinet, project, (row.length, row.width, row.thickness),
                                row.material, band_edges(row), row.band_thickness, row.grain, row.holes,
                                note=tr("{count} slots (CNC)", count=len(row.slots)) if getattr(row, "slots", ())
                                else "",
                                outline=tuple(getattr(row, "outline", ())),
                                outline_bands=tuple(getattr(row, "outline_bands", ())),
                                band_code=band_code(row, bands)))
    return labels


def solid_labels(rows: Iterable, project: str) -> list[Label]:
    """Solid-wood stock rows (``domain.solid.stock.StockRow``): grain always along the length.

    Extras cut from offcuts (buttons, corner blocks) are too small to label and are left out.
    """
    labels = []
    for row in rows:
        if row.group == "extra":
            continue
        for part_id in _ids(row.part_id, row.quantity):
            labels.append(Label(part_id, row.part_name, row.piece, project, tuple(row.net), row.species,
                                grain="length", note=row.note))
    return labels


# ---------------------------------------------------------------------------------------------- design (E+)
# The text lines of a label, in the default order: (key, size in points at the reference label 63.5 × 38.1 mm,
# bold, muted). The default design is the stage E2 layout exactly.
TEXT_FIELDS = (("part_id", 10.5, True, False), ("name", 7.5, True, False), ("unit", 6.0, False, True),
               ("size", 8.0, True, False), ("material", 6.0, False, False), ("holes", 6.0, False, True))
TEXT_SIZES = {"small": 0.8, "normal": 1.0, "large": 1.35}
GRAPHICS = ("barcode", "qr", "band", "company")
ELEMENTS = tuple(key for key, *_ in TEXT_FIELDS) + GRAPHICS     # E++: what can be placed freely
MIN_BOX = 2.0                     # mm: the smallest box the editor allows
MIN_BAR_MODULE = 0.19             # mm (7.5 mil): the narrowest Code 128 bar most scanners read
MIN_QR_MODULE = 0.30              # mm: the smallest QR module that prints and scans reliably
GRIDS = (0.0, 0.5, 1.0, 2.0)      # mm: snap steps of the editor (0 = off)


def field_names() -> dict[str, str]:
    return {"part_id": tr("Part ID"), "name": tr("Part name"), "unit": tr("Cabinet / piece and project"),
            "size": tr("Size"), "material": tr("Material and thickness"), "holes": tr("Holes or note"),
            "barcode": tr("Barcode"), "qr": tr("QR code"), "band": tr("Banding and grain drawing"),
            "company": tr("Company name and logo")}


def size_names() -> dict[str, str]:
    return {"small": tr("small"), "normal": tr("normal"), "large": tr("large")}


@dataclass(frozen=True)
class LabelField:
    key: str
    shown: bool = True
    size: str = "normal"


@dataclass(frozen=True)
class LabelDesign:
    """Which text lines a label shows, in which order and how large, and which drawings it has.

    E++: with ``free`` every shown element is painted in its box of ``boxes`` ((key, x, y, width,
    height) in mm from the top-left corner of a label of ``size``; scaled to other label sizes)."""
    fields: tuple[LabelField, ...] = tuple(LabelField(key) for key, *_ in TEXT_FIELDS)
    barcode: bool = True
    qr: bool = True
    band: bool = True
    company: bool = True
    free: bool = False
    boxes: tuple[tuple[str, float, float, float, float], ...] = ()
    size: tuple[float, float] = (0.0, 0.0)
    grid: float = 1.0

    def shown(self, key: str, company_shown: bool = True) -> bool:
        """Whether an element is printed (the company only with a name or a logo)."""
        if key in GRAPHICS:
            return getattr(self, key) and (key != "company" or company_shown)
        return next(item.shown for item in self.fields if item.key == key)

    def box(self, key: str, label_size: tuple[float, float],
            company_shown: bool = True) -> tuple[float, float, float, float]:
        """The element's box on a label of ``label_size`` (scaled from the size it was placed on)."""
        found = next((b[1:] for b in self.boxes if b[0] == key), None)
        if found is None:
            return auto_boxes(self, label_size, company_shown)[key]
        return _scaled(found, self.size, label_size)

    def placed(self, label_size: tuple[float, float], company_shown: bool = True) -> "LabelDesign":
        """The design switched to free placement with every element where it is now (nothing moves)."""
        boxes = {key: self.box(key, label_size, company_shown) for key in ELEMENTS}
        return replace(self, free=True, size=tuple(label_size), boxes=tuple((key, *boxes[key]) for key in ELEMENTS))

    def with_box(self, key: str, x: float, y: float, width: float, height: float,
                 label_size: tuple[float, float], company_shown: bool = True) -> "LabelDesign":
        """The design with one element in a new box (mm on a label of ``label_size``), kept inside the label."""
        design = self if self.boxes and tuple(self.size) == tuple(label_size) else self.placed(label_size,
                                                                                                company_shown)
        w = min(max(width, MIN_BOX), label_size[0])
        h = min(max(height, MIN_BOX), label_size[1])
        x = min(max(x, 0.0), label_size[0] - w)
        y = min(max(y, 0.0), label_size[1] - h)
        boxes = tuple((key, round(x, 2), round(y, 2), round(w, 2), round(h, 2)) if b[0] == key else b
                      for b in design.boxes)
        return replace(design, free=True, boxes=boxes)

    @staticmethod
    def texts(label: "Label") -> dict[str, str]:
        """The text of every text line of a label."""
        return {"part_id": label.part_id or "—", "name": label.name,
                "unit": " · ".join(bit for bit in (label.unit, label.project) if bit),
                "size": label.size_text + units.mm_suffix(), "material": label.material_text,
                "holes": " · ".join(bit for bit in (tr("{count} holes", count=label.holes) if label.holes else "",
                                                    label.note) if bit) or tr("no holes")}

    def lines(self, label: "Label") -> list[tuple[str, float, bool, bool]]:
        """(text, points, bold, muted) of the shown text lines, in order."""
        base = {key: (points, bold, muted) for key, points, bold, muted in TEXT_FIELDS}
        texts = self.texts(label)
        result = []
        for item in self.fields:
            if item.shown:
                points, bold, muted = base[item.key]
                result.append((texts[item.key], points * TEXT_SIZES[item.size], bold, muted))
        return result

    def moved(self, key: str, step: int) -> "LabelDesign":
        """The design with one text line moved up (-1) or down (+1)."""
        keys = [item.key for item in self.fields]
        index = keys.index(key)
        target = min(max(index + step, 0), len(keys) - 1)
        fields = list(self.fields)
        fields.insert(target, fields.pop(index))
        return replace(self, fields=tuple(fields))

    def with_field(self, key: str, **values) -> "LabelDesign":
        return replace(self, fields=tuple(replace(item, **values) if item.key == key else item
                                          for item in self.fields))

    def to_json(self) -> dict:
        data = {"fields": [{"key": f.key, "shown": f.shown, "size": f.size} for f in self.fields],
                **{name: getattr(self, name) for name in GRAPHICS}}
        if self.free or self.boxes:      # E++ (older designs keep their JSON)
            data.update(free=self.free, size=list(self.size), grid=self.grid,
                        boxes=[{"key": b[0], "x": b[1], "y": b[2], "width": b[3], "height": b[4]} for b in self.boxes])
        return data

    @classmethod
    def from_json(cls, data) -> "LabelDesign":
        """A saved design; anything unknown or missing falls back to the default (never fails)."""
        if not isinstance(data, dict):
            return cls()
        known = [key for key, *_ in TEXT_FIELDS]
        fields, seen = [], set()
        for item in data.get("fields", []) if isinstance(data.get("fields"), list) else []:
            if isinstance(item, dict) and item.get("key") in known and item["key"] not in seen:
                size = item.get("size") if item.get("size") in TEXT_SIZES else "normal"
                fields.append(LabelField(item["key"], bool(item.get("shown", True)), size))
                seen.add(item["key"])
        fields += [LabelField(key) for key in known if key not in seen]
        flags = {name: bool(data.get(name, True)) for name in GRAPHICS}
        design = cls(tuple(fields), **flags)
        try:                             # E++ free placement; anything odd falls back to the automatic layout
            size = tuple(float(v) for v in data.get("size", (0.0, 0.0)))
            boxes = {}
            for item in data.get("boxes", []) if isinstance(data.get("boxes"), list) else []:
                values = tuple(float(item[name]) for name in ("x", "y", "width", "height"))
                if item.get("key") in ELEMENTS and all(math.isfinite(v) and v >= 0 for v in values):
                    boxes[item["key"]] = values
            grid = float(data.get("grid", 1.0))
            if len(size) == 2 and all(math.isfinite(v) and v >= MIN_LABEL[1] for v in size) and boxes:
                filled = {**auto_boxes(design, size), **boxes}
                design = replace(design, free=bool(data.get("free", False)), size=size,
                                 boxes=tuple((key, *filled[key]) for key in ELEMENTS),
                                 grid=grid if grid in GRIDS else 1.0)
        except (TypeError, ValueError, KeyError, AttributeError):
            pass
        return design


def _scaled(box: tuple[float, float, float, float], source: tuple[float, float],
            target: tuple[float, float]) -> tuple[float, float, float, float]:
    if tuple(source) == tuple(target) or not source[0] or not source[1]:
        return tuple(box)
    fx, fy = target[0] / source[0], target[1] / source[1]
    return box[0] * fx, box[1] * fy, box[2] * fx, box[3] * fy


def auto_boxes(design: LabelDesign, label_size: tuple[float, float],
               company_shown: bool = True) -> dict[str, tuple[float, float, float, float]]:
    """E++: the boxes of the automatic layout (mm from the label's top-left), as ``labels_pdf.paint_label`` draws
    them: the text lines down the left, the barcode under them, QR code, banding drawing and company on the right.
    Hidden text lines get a small box at the top left, so they have a place when they are shown in free mode."""
    width, height = label_size
    pad = max(1.5, height * 0.045)
    gap = 1.0
    right = design.qr or design.band or (design.company and company_shown)
    qr_side = min(height - 2 * pad, width * 0.3) * (0.74 if height < 45 else 0.62) if right else 0.0
    text_width = width - 2 * pad - qr_side - (gap if right else 0.0)
    bar_height = max(4.5, height * 0.17) if design.barcode else 0.0
    boxes: dict[str, tuple[float, float, float, float]] = {}
    qr = (width - pad - qr_side, pad, qr_side, qr_side)
    company_height = 3.2 if design.company and company_shown else 0.0
    below = qr[1] + qr[3] + gap if design.qr else pad
    boxes["qr"] = qr if right else (width - pad - 12.0, pad, 12.0, 12.0)
    boxes["band"] = (qr[0], below, qr_side, max(height - pad - company_height - below, MIN_BOX)) if right else \
        (width - pad - 12.0, height - pad - 8.0, 12.0, 8.0)
    boxes["company"] = (qr[0] - 6.0, height - pad - 3.2, qr_side + 6.0, 3.2) if right else \
        (width - pad - 18.0, height - pad - 3.2, 18.0, 3.2)
    boxes["barcode"] = (pad, height - pad - (bar_height or 4.5), text_width, bar_height or 4.5)
    lines = [(key, points * TEXT_SIZES[item.size]) for item in design.fields if item.shown
             for key, points, *_ in TEXT_FIELDS if key == item.key]
    available = height - pad - bar_height - (gap if design.barcode else 0.0) - pad
    weights = sum(points for _, points in lines) or 1.0
    y = pad
    for key, points in lines:
        line_height = available * points / weights
        boxes[key] = (pad, y, text_width, line_height)
        y += line_height
    for key, *_ in TEXT_FIELDS:
        boxes.setdefault(key, (pad, pad, max(text_width, MIN_BOX), 3.5))
    return boxes


def snap(value: float, grid: float) -> float:
    """``value`` on the editor's grid (mm); a grid of 0 keeps it as it is (to 0.01 mm)."""
    return round(round(value / grid) * grid, 2) if grid else round(value, 2)


def design_warnings(design: LabelDesign, label: "Label", label_size: tuple[float, float],
                    company_shown: bool = True) -> list[str]:
    """E++: what would print badly with free placement: codes too small to scan, fields overlapping each other."""
    from mobilya.services.barcodes import BarcodeError, code128_modules, qr_matrix
    if not design.free:
        return []
    names = field_names()
    warnings = []
    shown = [key for key in ELEMENTS if design.shown(key, company_shown)]
    if "barcode" in shown and label.part_id:
        try:
            modules = len(code128_modules(label.part_id))
        except BarcodeError:
            modules = 0
        width = design.box("barcode", label_size)[2]
        if modules and width / modules < MIN_BAR_MODULE:
            warnings.append(tr("The barcode is too narrow to scan well: make it at least {width} mm wide.",
                               width=f"{modules * MIN_BAR_MODULE:.0f}"))
    if "qr" in shown:
        try:
            count = len(qr_matrix(label.qr_text)) + 4
        except BarcodeError:
            count = 0
        _, _, w, h = design.box("qr", label_size)
        if count and min(w, h) / count < MIN_QR_MODULE:
            warnings.append(tr("The QR code is too small to scan well: make it at least {side} mm square.",
                               side=f"{count * MIN_QR_MODULE:.0f}"))
    boxes = {key: design.box(key, label_size, company_shown) for key in shown}
    auto = auto_boxes(design, label_size, company_shown)
    moved = {key for key in shown if any(abs(a - b) > 0.01 for a, b in zip(boxes[key], auto[key]))}
    for first, second in itertools.combinations(shown, 2):
        a, b = boxes[first], boxes[second]
        if first not in moved and second not in moved:      # as the automatic layout has them (e.g. the company's
            continue                                        # right-aligned name beside the barcode)
        if min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]) > 0.3 and min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > 0.3:
            warnings.append(tr("{first} and {second} overlap on the label.", first=names[first],
                                  second=names[second]))
    return warnings


def design_presets() -> dict[str, tuple[str, LabelDesign]]:
    """Ready designs: the standard label, a large ID for the workshop floor, and a plain one."""
    standard = LabelDesign()
    large = standard.with_field("part_id", size="large").with_field("size", size="large")         .with_field("unit", shown=False).with_field("holes", shown=False)
    plain = LabelDesign(tuple(LabelField(key, key in ("part_id", "name", "size")) for key, *_ in TEXT_FIELDS),
                        barcode=False, qr=True, band=False, company=False)
    return {"standard": (tr("Standard (all fields)"), standard),
            "large": (tr("Large ID and size"), large),
            "plain": (tr("Plain: ID, name, size, QR"), plain)}


@dataclass
class LabelOptions:
    layout: LabelLayout = field(default_factory=lambda: LAYOUTS[DEFAULT_LAYOUT])
    company: str = ""
    logo: str = ""                     # path to a PNG/JPG; empty = none
    skip: int = 0                      # labels already used on the first sheet
    design: LabelDesign = field(default_factory=LabelDesign)       # E+: fields, order, sizes

    def pages(self, count: int) -> int:
        return math.ceil((count + self.skip) / self.layout.per_page) if count else 0
