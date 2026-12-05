"""Drawing sheets (November 2026): technical drawing pages of the project, laid out by the user.

A sheet is a paper (A4 to A0, landscape or portrait) with a border and a title block, and the views placed on it
where the user wants them (``View``, its centre in paper millimetres from the top left, and its scale):

* a front, side or top view of a cabinet (its parts as seen, the nearest drawn over the farther ones);
* a section taken from one of those views: a line across it (vertical or horizontal) that stands across one of the
  cabinet's axes at ``at`` mm, looked at one way (``look``); moving the line moves the section;
* a detail taken from any view or section: a circle (``centre`` and ``radius`` in the source's own mm) drawn larger
  at its own scale. A detail shows what lies in its circle: one round nothing is refused.

What a section cuts is worked out by ``services.sections`` from the cabinet itself. The sheets of a project are kept
in the project file (the document's metadata, ``META_KEY``): they are the project's, a sheet may show several
cabinets. Pure Python: the editor and the PDF paint what this gives.
"""
from dataclasses import dataclass, field, replace
import json
import math
from typing import Any, Iterable

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.services import sections as S

META_KEY = "MobilyaDrawingSheets"
PAPERS = {"A4": (297.0, 210.0), "A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0),
          "A0": (1189.0, 841.0)}
ORIENTATIONS = ("landscape", "portrait")
BASE_KINDS = ("front", "side", "top", "left")      # side: from the right; left (Nov. 2026): from the left
KINDS = BASE_KINDS + ("section", "detail")
# Paper mm per model mm: 5:1 … 1:50 (the standard scales of furniture drawings).
SCALES = (5.0, 2.0, 1.0, 0.5, 0.2, 0.1, 1 / 15, 0.05, 0.04, 0.02)
MARGIN = 10.0                   # paper mm: the border's distance from the paper's edge
TITLE_W, TITLE_H = 180.0, 40.0  # the title block in the bottom right corner
FIELDS = ("product", "code", "drawn", "checked", "note")
LETTERS = S.LETTERS
MAX_SHEETS = 50
MAX_VIEWS = 40
MAX_DIMS = 300
DIM_KINDS = ("h", "v", "a")     # November 2026: a measure across (u), up (v) or along the two points ("aligned")
DIM_GAP = 10.0                  # paper mm: an overall measure's line from its view
EPS = 1e-6


def scale_text(scale: float) -> str:
    """2.0 → "2:1", 0.1 → "1:10"."""
    if scale >= 1 - EPS:
        return f"{scale:g}:1"
    return f"1:{round(1 / scale):g}"


def parse_scale(text: str) -> float:
    """ "1:10", "2:1", "1/15" or "10" (= 1:10) → paper mm per model mm; a translated ValueError when unusable."""
    words = str(text).strip().replace(" ", "").replace("/", ":").replace(",", ".")
    try:
        if ":" in words:
            a, b = (float(w) for w in words.split(":", 1))
            value = a / b
        else:
            value = 1 / float(words)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(tr("Write a scale as 1:10 or 2:1.")) from exc
    if not 0.005 <= value <= 10:
        raise ValueError(tr("A scale goes from 1:200 to 10:1."))
    return value


def nearest_scale(wanted: float) -> float:
    """The largest standard scale not larger than ``wanted`` (the smallest when none is)."""
    return next((s for s in SCALES if s <= wanted + EPS), SCALES[-1])


@dataclass(frozen=True)
class View:
    """A view on a sheet. ``x``, ``y``: where its centre is on the paper (mm from the top left)."""
    id: str
    kind: str
    cabinet: str
    x: float
    y: float
    scale: float
    source: str = ""            # a section's or detail's view
    axis: str = ""              # a section: the axis its plane stands across
    at: float = 0.0             # … where (cabinet mm)
    look: int = 1               # … looked at towards +axis (1) or -axis (-1)
    centre: tuple = (0.0, 0.0)  # a detail: its circle in the source's own mm
    radius: float = 0.0
    label: str = ""             # a section's or detail's letter
    title: bool = True          # its title (A–A, B (2:1)) under or over it
    fasteners: bool = True      # a section or detail: the screws, dowels and connectors in the holes
    measures: bool = True       # a detail of a section: its chains of measures
    joints: str = "connector"   # a section: which joint it draws where several share a place (sections.JOINT_CHOICES)
    hidden: bool = True         # a front, side or top view (and its details): the hidden lines, dashed (Nov. 2026)

    def to_json(self) -> dict:
        data = {"id": self.id, "kind": self.kind, "cabinet": self.cabinet, "x": round(self.x, 2),
                "y": round(self.y, 2), "scale": self.scale}
        for name in ("title", "fasteners", "measures", "hidden"):     # written only when turned off
            if not getattr(self, name):
                data[name] = False
        if self.joints != "connector":
            data["joints"] = self.joints
        if self.kind == "section":
            data.update(source=self.source, axis=self.axis, at=round(self.at, 2), look=self.look, label=self.label)
        elif self.kind == "detail":
            data.update(source=self.source, centre=[round(v, 2) for v in self.centre], radius=round(self.radius, 2),
                        label=self.label)
        return data


@dataclass(frozen=True)
class Dim:
    """November 2026: a measure on a view, from ``a`` to ``b`` (points of the view's own mm, so it moves and scales
    with the view): "h" measures across (u), "v" up (v), "a" along the two points. ``at``: where its line stands, the v
    of an "h" line, the u of a "v" line, an "a" line's distance from the points (view mm, + to the left of a→b)."""
    id: str
    view: str
    a: tuple
    b: tuple
    kind: str = "h"
    at: float = 0.0

    def value(self) -> float:
        du, dv = self.b[0] - self.a[0], self.b[1] - self.a[1]
        return abs(du) if self.kind == "h" else abs(dv) if self.kind == "v" else math.hypot(du, dv)

    def line(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """The two ends of its line (view mm), where the arrows are."""
        (au, av), (bu, bv) = self.a, self.b
        if self.kind == "h":
            return (au, self.at), (bu, self.at)
        if self.kind == "v":
            return (self.at, av), (self.at, bv)
        length = math.hypot(bu - au, bv - av) or 1.0
        nu, nv = -(bv - av) / length * self.at, (bu - au) / length * self.at
        return (au + nu, av + nv), (bu + nu, bv + nv)

    def to_json(self) -> dict:
        return {"id": self.id, "view": self.view, "a": [round(c, 2) for c in self.a],
                "b": [round(c, 2) for c in self.b], "kind": self.kind, "at": round(self.at, 2)}


def dim_text(value: float) -> str:
    """A measure's words: whole millimetres, a tenth where it has one."""
    rounded = round(value, 1)
    return f"{rounded:g}" if abs(rounded - round(rounded)) > 0.05 else f"{round(rounded):g}"


@dataclass(frozen=True)
class Sheet:
    id: str
    name: str
    paper: str = "A3"
    orientation: str = "landscape"
    views: tuple = ()
    fields: tuple = ()          # (key, text) of the title block (FIELDS)
    dims: tuple = ()            # November 2026: the measures on its views (``Dim``)

    @property
    def size(self) -> tuple[float, float]:
        long, short = PAPERS[self.paper]
        return (long, short) if self.orientation == "landscape" else (short, long)

    def field(self, key: str) -> str:
        return dict(self.fields).get(key, "")

    def view(self, view_id: str) -> View | None:
        return next((v for v in self.views if v.id == view_id), None)

    def to_json(self) -> dict:
        data = {"id": self.id, "name": self.name, "paper": self.paper, "orientation": self.orientation,
                "views": [v.to_json() for v in self.views], "fields": dict(self.fields)}
        if self.dims:
            data["dims"] = [d.to_json() for d in self.dims]
        return data

    def dim(self, dim_id: str) -> "Dim | None":
        return next((d for d in self.dims if d.id == dim_id), None)

    def next_dim_id(self) -> str:
        used = {d.id for d in self.dims}
        return next(f"D{k}" for k in range(1, 100000) if f"D{k}" not in used)

    def with_dim(self, dim: Dim) -> "Sheet":
        if self.view(dim.view) is None:
            raise ValueError(tr("The view of this measure is gone."))
        if self.dim(dim.id) is None and len(self.dims) >= MAX_DIMS:
            raise ValueError(tr("A sheet holds at most {count} measures.", count=MAX_DIMS))
        dims = [dim if d.id == dim.id else d for d in self.dims]
        if self.dim(dim.id) is None:
            dims.append(dim)
        return replace(self, dims=tuple(dims))

    def without_dims(self, ids: Iterable) -> "Sheet":
        gone = set(ids)
        return replace(self, dims=tuple(d for d in self.dims if d.id not in gone))

    def next_id(self) -> str:
        used = {v.id for v in self.views}
        return next(f"V{k}" for k in range(1, 10000) if f"V{k}" not in used)

    def next_label(self) -> str:
        used = {v.label for v in self.views if v.label}
        return next((letter for letter in LETTERS if letter not in used), f"S{len(used) + 1}")

    def with_view(self, view: View) -> "Sheet":
        if self.view(view.id) is None and len(self.views) >= MAX_VIEWS:
            raise ValueError(tr("A sheet holds at most {count} views.", count=MAX_VIEWS))
        views = [view if v.id == view.id else v for v in self.views]
        if self.view(view.id) is None:
            views.append(view)
        return replace(self, views=tuple(views))

    def without(self, view_id: str) -> "Sheet":
        """Without a view and every view taken from it (a section's details, a view's sections…)."""
        gone = {view_id}
        changed = True
        while changed:
            changed = False
            for v in self.views:
                if v.source in gone and v.id not in gone:
                    gone.add(v.id)
                    changed = True
        return replace(self, views=tuple(v for v in self.views if v.id not in gone),
                       dims=tuple(d for d in self.dims if d.view not in gone))


@dataclass(frozen=True)
class Sheets:
    sheets: tuple = ()

    def text(self) -> str:
        return json.dumps({"sheets": [s.to_json() for s in self.sheets]}, ensure_ascii=False,
                          separators=(",", ":")) if self.sheets else ""

    def to_json(self) -> dict:
        return {"sheets": [s.to_json() for s in self.sheets]}

    @classmethod
    def read(cls, text: str) -> "Sheets":
        try:
            return cls.from_json(text) if text else cls()
        except ValueError:
            return cls()

    @classmethod
    def from_json(cls, data: Any) -> "Sheets":
        """Checked sheets; a translated ValueError says what is wrong."""
        wrong = ValueError(tr("The drawing sheets are not readable."))
        if isinstance(data, str):
            try:
                data = json.loads(data) if data.strip() else {}
            except json.JSONDecodeError as exc:
                raise wrong from exc
        if not isinstance(data, dict):
            raise wrong
        sheets = []
        try:
            for item in data.get("sheets", []):
                views = []
                for v in item.get("views", []):
                    view = View(str(v["id"]), str(v["kind"]), str(v.get("cabinet", "")), float(v["x"]), float(v["y"]),
                                float(v["scale"]), str(v.get("source", "")), str(v.get("axis", "")),
                                float(v.get("at", 0.0)), 1 if int(v.get("look", 1)) >= 0 else -1,
                                tuple(float(c) for c in v.get("centre", (0.0, 0.0))), float(v.get("radius", 0.0)),
                                str(v.get("label", ""))[:3], bool(v.get("title", True)),
                                bool(v.get("fasteners", True)), bool(v.get("measures", True)),
                                str(v.get("joints", "connector")), bool(v.get("hidden", True)))
                    if view.kind not in KINDS or not 0.005 <= view.scale <= 10 or len(view.centre) != 2 or \
                            not all(math.isfinite(c) for c in (view.x, view.y, view.at, view.radius, *view.centre)):
                        raise wrong
                    if view.joints not in S.JOINT_CHOICES:
                        raise wrong
                    if view.kind == "section" and view.axis not in S.AXES:
                        raise wrong
                    if view.kind == "detail" and view.radius <= 0:
                        raise wrong
                    views.append(view)
                fields = item.get("fields", {}) or {}
                dims = []
                for d in item.get("dims", []) or []:
                    dim = Dim(str(d["id"]), str(d["view"]), tuple(float(c) for c in d["a"]),
                              tuple(float(c) for c in d["b"]), str(d.get("kind", "h")), float(d.get("at", 0.0)))
                    if dim.kind not in DIM_KINDS or len(dim.a) != 2 or len(dim.b) != 2 or \
                            not all(math.isfinite(c) for c in (*dim.a, *dim.b, dim.at)):
                        raise wrong
                    dims.append(dim)
                sheet = Sheet(str(item["id"]), str(item.get("name", "")), str(item.get("paper", "A3")),
                              str(item.get("orientation", "landscape")), tuple(views),
                              tuple((k, str(fields[k])[:200]) for k in FIELDS if fields.get(k)), tuple(dims))
                if sheet.paper not in PAPERS or sheet.orientation not in ORIENTATIONS or len(views) > MAX_VIEWS:
                    raise wrong
                ids = [v.id for v in views]
                if len(set(ids)) != len(ids) or any(v.source and v.source not in ids for v in views):
                    raise wrong
                dim_ids = [d.id for d in dims]
                if len(set(dim_ids)) != len(dim_ids) or len(dims) > MAX_DIMS or any(d.view not in ids for d in dims):
                    raise wrong
                sheets.append(sheet)
        except (KeyError, TypeError) as exc:
            raise wrong from exc
        ids = [s.id for s in sheets]
        if len(set(ids)) != len(ids) or len(sheets) > MAX_SHEETS:
            raise wrong
        return cls(tuple(sheets))

    def sheet(self, sheet_id: str) -> Sheet | None:
        return next((s for s in self.sheets if s.id == sheet_id), None)

    def with_sheet(self, sheet: Sheet) -> "Sheets":
        if self.sheet(sheet.id) is None and len(self.sheets) >= MAX_SHEETS:
            raise ValueError(tr("A project holds at most {count} sheets.", count=MAX_SHEETS))
        sheets = [sheet if s.id == sheet.id else s for s in self.sheets]
        if self.sheet(sheet.id) is None:
            sheets.append(sheet)
        return Sheets(tuple(sheets))

    def without(self, sheet_id: str) -> "Sheets":
        return Sheets(tuple(s for s in self.sheets if s.id != sheet_id))

    def new_sheet(self, paper: str = "A3", orientation: str = "landscape", fields: Iterable = ()) -> Sheet:
        used = {s.id for s in self.sheets}
        number = next(k for k in range(1, 10000) if f"P{k}" not in used)
        return Sheet(f"P{number}", tr("Sheet {number}", number=number), paper, orientation, (), tuple(fields))


# --- what a view shows ---------------------------------------------------------------------------------------------
@dataclass
class Picture:
    """A view's drawing in its own mm (u right, v up): boxes of a cabinet view (role, group, box) drawn in order, or a
    section; ``extent`` (u0, v0, u1, v1); ``clip``: a detail's circle (centre, radius)."""
    kind: str
    extent: tuple
    boxes: list = field(default_factory=list)
    section: S.Section | None = None
    clip: tuple | None = None
    source_kind: str = ""
    shapes: dict = field(default_factory=dict)      # November 2026: role -> outline of a shaped board seen face on
    hidden: list = field(default_factory=list)      # November 2026: holes and grooves seen through (sections.Hidden)
    tangents: list = field(default_factory=list)    # December 2026: bent boards' smooth edges (view_tangents)


def label_free(sheet: Sheet, view: View, label: str) -> bool:
    """Whether a letter is free for a view (no other view of the sheet has it)."""
    return bool(label) and all(v.label != label for v in sheet.views if v.id != view.id)


def view_cut(view: View, source: View) -> S.Cut:
    return S.Cut(view.label or "A", source.kind, view.axis, view.at, view.look)


def picture(sheet: Sheet, view: View, cabinets: dict, materials: Iterable = (), models: dict | None = None) -> Picture:
    """What a view draws: ``cabinets`` by name (``Cabinet``), ``models`` the inspected cabinets (for their bound
    parts' joints and their placement height); a ValueError when its cabinet or source is gone."""
    cabinet = cabinets.get(view.cabinet)
    if cabinet is None:
        raise ValueError(tr("The cabinet of this view is no longer in the project."))
    if view.kind in BASE_KINDS:
        from mobilya.domain.fittings import fittings
        model = (models or {}).get(view.cabinet)
        plan = None
        elevation = 0.0
        if hasattr(cabinet, "own_plan"):                # November 2026: with the bound boards placed in it
            plan = cabinet.plan()
            found = cabinet.fittings()
        else:
            if model:                                   # with its bound parts' joints
                from mobilya.domain.drilling import model_plan
                plan = model_plan(model, cabinet)
                elevation = float((model.get("placement") or {}).get("z", 0.0))
            found = fittings(cabinet, elevation, plan)  # November 2026: the legs and handles drawn as well
        boxes = S.view_outlines(cabinet, view.kind, found)
        return Picture(view.kind, S.view_extent(cabinet, view.kind), boxes,
                       shapes=S.view_shapes(cabinet, view.kind, found), hidden=S.view_hidden(cabinet, view.kind, plan),
                       tangents=S.view_tangents(cabinet, view.kind))
    source = sheet.view(view.source)
    if source is None:
        raise ValueError(tr("The view this one is taken from is gone."))
    if view.kind == "section":
        if source.kind not in BASE_KINDS:
            raise ValueError(tr("A section is taken from a front, side or top view."))
        cut = view_cut(view, source)
        model = (models or {}).get(view.cabinet)
        if hasattr(cabinet, "own_plan"):
            found = S.section(cabinet, cut, materials=materials, prefer=view.joints)
        elif model:
            found = S.section_of(model, cut, materials, view.joints)
        else:
            found = S.section(cabinet, cut, materials=materials, prefer=view.joints)
        return Picture("section", found.extent(), section=found)
    base = picture(sheet, source, cabinets, materials, models)
    (cu, cv), r = view.centre, view.radius
    return Picture("detail", (cu - r, cv - r, cu + r, cv + r), base.boxes, base.section, (view.centre, r), base.kind,
                   base.shapes, base.hidden, base.tangents)


def shows_something(found: Picture, centre: tuple, radius: float) -> bool:
    """Whether a circle on a picture takes in any of what it draws (a detail of nothing is refused)."""
    cu, cv = centre

    def meets(a: float, b: float, c: float, d: float) -> bool:
        nu, nv = min(max(cu, a), c), min(max(cv, b), d)
        return math.hypot(nu - cu, nv - cv) < radius
    if found.section is not None:
        for face in found.section.faces:
            us, vs = [p[0] for p in face.outline], [p[1] for p in face.outline]
            if meets(min(us), min(vs), max(us), max(vs)):
                return True
        return False
    return any(meets(*box) for _, _, box in found.boxes)


def section_line(source: View, vertical: bool) -> str:
    """The axis a section line on a view stands across: a vertical line across the view's u axis."""
    u, v = S.VIEW_AXES[source.kind]
    return S.AXES[u if vertical else v]


def u_sign(source: View) -> int:
    """-1 on a view whose u runs against its axis (the left side view: Y to the left), else 1."""
    return -1 if source.kind in S.MIRRORED_VIEWS else 1


def line_of(view: View, source: View) -> tuple[bool, float]:
    """(vertical, coordinate on the source view) of a section's line on its source view."""
    u, _ = S.VIEW_AXES[source.kind]
    vertical = S.AXES.index(view.axis) == u
    return vertical, view.at * u_sign(source) if vertical else view.at


def line_at(source: View, vertical: bool, coordinate: float) -> float:
    """Where a section line drawn at ``coordinate`` of its source view stands along the cabinet's axis."""
    return coordinate * u_sign(source) if vertical else coordinate


def three_views(sheet: Sheet, cabinet: str, extents: dict, taken: Iterable = (), gap: float = 20.0) -> list[View]:
    """November 2026: the front, top and left side views of a cabinet as the first-angle projection lays them out
    (ISO 128-30, the European method): the top view under the front view, the left side view to its right, at one
    scale, the top view's X in line with the front's and the side view's Z with the front's. ``extents``: the three
    views' extents by kind; the group goes where the sheet is free of ``taken`` (paper boxes)."""
    front, top = extents["front"], extents["top"]
    width, height, depth = front[2] - front[0], front[3] - front[1], top[3] - top[1]
    left, top_edge, right, bottom = drawing_area(sheet)
    edge = DIM_GAP + 14.0                   # room round the group for its overall measures
    room = (right - left - gap - 2 * edge, bottom - top_edge - gap - 2 * edge)
    same = [v.scale for v in sheet.views if v.kind in BASE_KINDS]
    scale = same[0] if same else fitting_scale((0.0, 0.0, width + depth, height + depth), room)
    w, h, d = width * scale, height * scale, depth * scale
    size = (w + gap + d, h + gap + d)
    corner = (left + size[0] / 2 + edge, top_edge + size[1] / 2 + edge)
    centre = free_place(sheet, size, corner, taken)         # in the top left corner when it is free
    fx, fy = centre[0] - size[0] / 2 + w / 2, centre[1] - size[1] / 2 + h / 2
    used = {v.id for v in sheet.views}
    ids = [f"V{k}" for k in range(1, 10000) if f"V{k}" not in used][:3]
    return [View(ids[0], "front", cabinet, round(fx, 1), round(fy, 1), scale),
            View(ids[1], "top", cabinet, round(fx, 1), round(fy + h / 2 + gap + d / 2, 1), scale),
            View(ids[2], "left", cabinet, round(fx + w / 2 + gap + d / 2, 1), round(fy, 1), scale)]


# --- placing views on the paper ------------------------------------------------------------------------------------
def drawing_area(sheet: Sheet) -> tuple[float, float, float, float]:
    """(left, top, right, bottom) paper mm inside the border, above the title block's top."""
    width, height = sheet.size
    return MARGIN, MARGIN, width - MARGIN, height - MARGIN - TITLE_H


def to_paper(view: View, found: Picture, u: float, v: float) -> tuple[float, float]:
    """A point of a view's own mm on the paper (mm from the top left): the view's extent centred on (x, y)."""
    u0, v0, u1, v1 = found.extent
    return view.x + (u - (u0 + u1) / 2) * view.scale, view.y - (v - (v0 + v1) / 2) * view.scale


def from_paper(view: View, found: Picture, x: float, y: float) -> tuple[float, float]:
    u0, v0, u1, v1 = found.extent
    return (u0 + u1) / 2 + (x - view.x) / view.scale, (v0 + v1) / 2 - (y - view.y) / view.scale


def paper_box(view: View, found: Picture) -> tuple[float, float, float, float]:
    """(left, top, right, bottom) paper mm the view takes."""
    u0, v0, u1, v1 = found.extent
    a, b = to_paper(view, found, u0, v1)
    c, d = to_paper(view, found, u1, v0)
    return a, b, c, d


def fitting_scale(extent: tuple, room: tuple[float, float]) -> float:
    """The largest standard scale at which an extent fits a room (paper mm)."""
    width, height = max(extent[2] - extent[0], 1.0), max(extent[3] - extent[1], 1.0)
    return nearest_scale(min(room[0] / width, room[1] / height))


def free_place(sheet: Sheet, size: tuple[float, float], near: tuple[float, float] | None = None,
               taken: Iterable = ()) -> tuple[float, float]:
    """A centre on the drawing area where a view of ``size`` (paper mm) meets no other (``taken`` boxes), as near
    ``near`` as there is one; the area's centre when nothing is free."""
    left, top, right, bottom = drawing_area(sheet)
    taken = list(taken)
    w, h = size
    gap = 12.0
    best = None
    target = near or (left + w / 2 + gap, top + h / 2 + gap)
    step = 5.0
    y = top + h / 2 + gap
    while y <= bottom - h / 2:
        x = left + w / 2 + gap
        while x <= right - w / 2:
            box = (x - w / 2 - gap, y - h / 2 - gap, x + w / 2 + gap, y + h / 2 + gap)
            if not any(box[0] < t[2] and box[2] > t[0] and box[1] < t[3] and box[3] > t[1] for t in taken):
                distance = math.hypot(x - target[0], y - target[1])
                if best is None or distance < best[0]:
                    best = (distance, (x, y))
            x += step
        y += step
    return best[1] if best else ((left + right) / 2, (top + bottom) / 2)


# --- measures ------------------------------------------------------------------------------------------------------
def snap_points(found: Picture) -> list[tuple[float, float]]:
    """November 2026: the points a measure snaps to on a view (view mm): the corners of its parts and shapes, of a
    section's cut faces and what it sees beyond."""
    points: list[tuple[float, float]] = []
    if found.section is not None:
        for face in found.section.faces:
            points += [tuple(p) for p in face.outline]
        for box in found.section.beyond:
            points += [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]
        for outline in found.section.beyond_shapes:
            points += [tuple(p) for p in outline]
    else:
        for role, _, (a, b, c, d) in found.boxes:
            outline = found.shapes.get(role)
            points += [tuple(p) for p in outline] if outline else [(a, b), (c, b), (c, d), (a, d)]
    if found.clip is not None:
        (cu, cv), r = found.clip
        points = [p for p in points if math.hypot(p[0] - cu, p[1] - cv) <= r + EPS]
    return points


def dim_line_at(found: Picture, a: tuple, b: tuple, kind: str, scale: float) -> float:
    """Where a new measure's line goes: outside the view on the nearer side, ``DIM_GAP`` paper mm off it."""
    u0, v0, u1, v1 = found.extent
    off = DIM_GAP / scale
    if kind == "h":
        return v1 + off if (a[1] + b[1]) / 2 >= (v0 + v1) / 2 else v0 - off
    if kind == "v":
        return u0 - off if (a[0] + b[0]) / 2 <= (u0 + u1) / 2 else u1 + off
    return off


def overall_dims(sheet: Sheet, view: View, found: Picture) -> list[Dim]:
    """November 2026: a front, side, top or left view's overall measures: its width above it (under a top view) and
    its height on its left (on a left side view's right), not again where the same measure stands."""
    if view.kind not in BASE_KINDS:
        return []
    u0, v0, u1, v1 = found.extent
    off = DIM_GAP / view.scale
    found_dims = []
    used = {d.id for d in sheet.dims}
    free = (f"D{k}" for k in range(1, 100000) if f"D{k}" not in used)
    taken = {(d.kind, round(d.a[0], 1), round(d.a[1], 1), round(d.b[0], 1), round(d.b[1], 1))
             for d in sheet.dims if d.view == view.id}
    across = (u0, v0), (u1, v0)
    up = (u0, v0), (u0, v1)
    h_at = v0 - off if view.kind == "top" else v1 + off
    if view.kind == "left":
        up = (u1, v0), (u1, v1)
    v_at = u1 + off if view.kind == "left" else u0 - off
    for kind, (a, b), at in (("h", across, h_at), ("v", up, v_at)):
        if (kind, round(a[0], 1), round(a[1], 1), round(b[0], 1), round(b[1], 1)) in taken:
            continue
        found_dims.append(Dim(next(free), view.id, a, b, kind, at))
    return found_dims


__all__ = ["BASE_KINDS", "DIM_KINDS", "Dim", "dim_line_at", "dim_text", "overall_dims", "snap_points", "FIELDS", "KINDS", "META_KEY", "ORIENTATIONS", "PAPERS", "Picture", "SCALES", "Sheet",
           "Sheets", "View", "drawing_area", "fitting_scale", "free_place", "from_paper", "line_at", "line_of",
           "nearest_scale", "paper_box", "parse_scale", "picture", "scale_text", "label_free", "section_line",
           "shows_something", "three_views", "to_paper", "u_sign", "view_cut"]
