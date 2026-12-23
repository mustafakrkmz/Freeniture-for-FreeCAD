"""Sheet programs (E+): one RS-274 program per sheet of the sheet plan, cut and drilled in one clamping.

The sheet plan places every panel at its saw size (edge band thickness subtracted). For a router
the parts need a gap of at least the outline endmill's diameter (the saw plan only leaves the
blade's kerf) and the tool must stay on the sheet, so the plan is made again with that gap and
edge trim when the saw plan is too tight; otherwise the router sheets are the saw sheets.

Each part lies with one large face up: the face with the most operations. Its holes, grooves,
pockets and cut-outs are machined first, every tool once for the whole sheet (drills first, the
outline endmill last); then the parts are cut out, small parts first and the largest last, the
tool outside each part, holding the parts with tabs or an onion skin (a thin layer cut through
by a last pass, for a vacuum table). What is not on the top face (the other face, edge holes,
pocket screws) is listed in the header, the README and the sheet page; the per-face programs and
DXF files stay for it.

E++: with the profile's ``router_nesting = "free"`` the router sheets are nested freely
(``nesting.nest(method="free")``), and a small part of a worktop's board may lie inside a through
cut-out of a worktop (part-in-part). Such a cut-out (its "drop") is then cut after the parts inside
it are cut out (tabs: just before its worktop's outline; onion skin: before its worktop's last
pass), with the outline endmill, and the validator treats the drop as free space and checks that
order. ``sheet_plan`` checks every layout geometrically (``nesting.layout_problems``).

Sheet coordinates: X along the sheet length, Y along its width, (0,0) the sheet's lower-left
corner; the machine profile places them like a panel face (origin corner, mirroring, units).
``validate_sheet`` re-runs the program in the simulator: nothing outside the sheet, no tool
crossing into another part, no part cut into by its own outline, depths within the board
except through cuts, no rapid move below safe Z, and every part separated all round except its
tabs, after all of its own operations. Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import dataclass, field, replace
import math
from typing import Any, Iterable

from mobilya.i18n import tr
from mobilya.services.gcode import (
    GcodeError, Move, Program, _Writer, _bore, _cutout, _depth_steps, _drill, _drill_for, _endmill_for,
    _mill_area, naive_loads, tool_sequence, validate,
)
from mobilya.services.machining import Area, Bore, FaceJob, MachineProfile, Placement, Tool, moved_area

EPS = 1e-6


# ------------------------------------------------------------------------------------------ model
@dataclass(frozen=True)
class LeftOut:
    """Work on a part that its sheet program does not do."""
    kind: str                              # "other_face" | "edge" | "jig" | "mismatch"
    count: int = 0
    face: str = ""

    def text(self) -> str:
        """In the interface language (sheet page, messages)."""
        if self.kind == "other_face":
            return tr("{count} operations on the other face ({face}): turn the part over", count=self.count,
                      face=self.face)
        if self.kind == "edge":
            return tr("{count} edge holes: edge program or drilling unit", count=self.count)
        if self.kind == "jig":
            return tr("{count} pocket screws: drilled with the jig", count=self.count)
        if self.kind == "mitre":
            return tr("mitred end: cut on the saw or with the worktop jig (see its DXF)")
        if self.kind == "shape":
            return tr("shaped board ({shape}): cut out as its rectangle here; cut its angled edges on the saw or with "
                      "its own outline program (see its DXF)", shape=self.face)
        if self.kind == "profile":
            return tr("{count} edge profiles (chamfer, roundover, cove): cut them with the profile cutter",
                      count=self.count)
        if self.kind == "design":
            return tr("Formniture design ({count} cuts): mill it with the front's own program", count=self.count)
        return tr("operations not placed (size mismatch)")

    def english(self) -> str:
        """For the G-code header (ASCII English)."""
        return {"other_face": f"{self.count} operations on the other face ({self.face}): turn the part over",
                "edge": f"{self.count} edge holes: edge program or drilling unit",
                "jig": f"{self.count} pocket screws: drilled with the jig",
                "mitre": "mitred end: cut on the saw or with the worktop jig (see its DXF)",
                "shape": "shaped board: cut out as its rectangle here; angled edges on the saw or with its own "
                         "outline program (see its DXF)",
                "profile": f"{self.count} edge profiles (chamfer, roundover, cove): cut with the profile cutter",
                "design": f"Formniture design ({self.count} cuts): mill it with the front's own program"}.get(self.kind, "operations not placed (size mismatch)")


@dataclass(frozen=True)
class SheetPart:
    part_id: str
    name: str                              # "Left side · Kitchen 1"
    x: float                               # saw rectangle on the sheet (sheet coordinates, mm)
    y: float
    size_x: float
    size_y: float
    face: str = ""                         # the face machined here ("" = only cut out)
    bores: tuple[Bore, ...] = ()           # in sheet coordinates
    areas: tuple[Area, ...] = ()
    left_out: tuple[LeftOut, ...] = ()     # what this program does not do (other face, edges, jig)
    rotated: bool = False                  # E++: placed turned by 90° in the sheet plan

    @property
    def rect(self) -> tuple[float, float, float, float]:
        return self.x, self.y, self.x + self.size_x, self.y + self.size_y

    @property
    def area(self) -> float:
        return self.size_x * self.size_y


@dataclass
class SheetJob:
    index: int                             # 1-based over all sheets of the export
    sheet_id: str                          # "M1-SH01" (E+), "SH01" without a project code
    stem: str                              # file name without the extension
    material: str
    thickness: float
    length: float
    width: float
    trim: float
    gap: float
    parts: list[SheetPart] = field(default_factory=list)

    def face_job(self) -> FaceJob:
        """The whole sheet as one face (for the placement, the validator and the SVG preview)."""
        return FaceJob(self.stem, self.sheet_id, f"{tr('Sheet')} {self.index}", self.length, self.width,
                       self.thickness, self.material, True,
                       tuple(b for p in self.parts for b in p.bores), tuple(a for p in self.parts for a in p.areas))

    def cut_order(self) -> list[SheetPart]:
        """Small parts first, the largest last (they hold the sheet together longest)."""
        return sorted(self.parts, key=lambda p: (p.area, p.part_id))


@dataclass
class SheetPlan:
    sheets: list[SheetJob]
    renested: bool                         # the saw plan was too tight for the router
    gap: float
    trim: float
    oversized: list[str] = field(default_factory=list)
    method: str = "saw"                    # E++: "saw" (guillotine cuts) or "free" (router nesting)
    inner: dict = field(default_factory=dict)    # E++: part ID → ID of the worktop whose cut-out it lies in


# ------------------------------------------------------------------------------------------ building
def contour_tool(profile: MachineProfile) -> Tool | None:
    return max((t for t in profile.tools if t.kind == "endmill"), key=lambda t: t.diameter, default=None)


def router_spacing(profile: MachineProfile, kerf: float, trim: float) -> tuple[float, float]:
    """(gap between parts, edge trim) a router needs: the outline endmill's diameter + the profile's gap.

    The tool runs outside each part, so the whole cutter (one diameter) lies between the part and
    the sheet edge: the trim is at least that diameter plus the gap, and ``validate_sheet`` (tool on
    the sheet) accepts every outline.
    """
    tool = contour_tool(profile)
    diameter = tool.diameter if tool else 0.0
    return max(kerf, diameter + profile.part_gap), max(trim, diameter + profile.part_gap)


def router_catalog(catalog: Any, profile: MachineProfile) -> Any:
    """The catalogue with the gap and the trim the router needs (itself when the saw's are enough)."""
    gap, trim = router_spacing(profile, catalog.kerf, catalog.trim)
    wider = gap > catalog.kerf + EPS or trim > catalog.trim + EPS
    return replace(catalog, kerf=gap, trim=trim) if wider else catalog


@dataclass(frozen=True)
class _Source:
    """One part of the project as the sheet programs need it."""
    name: str
    length_axis_u: bool                    # the face's u runs along the part's cut length
    job: FaceJob | None                    # the top face (None: nothing to machine on a large face)
    left_out: tuple[LeftOut, ...]
    other: FaceJob | None = None           # E++: the opposite large face when it has work (the second side)

    def frame(self) -> tuple[float, float, tuple[float, float, float, float]] | None:
        """(width, height, band) of the face lying up, in its own view; None when neither face has work.

        Opposite faces share their axes, the u axis mirrored (each is seen from outside), so a part with
        work only underneath takes its frame from that face with the left and right bands swapped."""
        if self.job is not None:
            return self.job.width, self.job.height, self.job.band
        if self.other is not None:
            left, bottom, right, top = self.other.band
            return self.other.width, self.other.height, (right, bottom, left, top)
        return None


def _ops(job: FaceJob) -> int:
    return sum(1 for b in job.bores if b.angled is None) + len(job.areas)


def part_sources(entries: Iterable[Any], worktops: Iterable[FaceJob] = ()) -> dict[str, _Source]:
    """``{part ID: source}`` for every cabinet panel (and worktop top face) with an ID."""
    from mobilya.services.machining import view_job
    sources: dict[str, _Source] = {}
    for entry in entries:
        parts = {p.role: p for p in entry.cabinet.parts()}
        drilled = set(entry.plan.roles())
        for role, part in parts.items():
            part_id = entry.part_id(role)
            if not part_id:
                continue
            views = entry.plan.face_views(role) if role in drilled else []
            jobs = [(view, view_job(view, part, "", part_id)) for view in views]
            large = [(view, job) for view, job in jobs if job.main]
            notes: list[LeftOut] = []
            top = max(large, key=lambda item: _ops(item[1]), default=None) if large else None
            if top is not None and not _ops(top[1]):
                top = None
            other = None
            for view, job in large:
                if top is not None and view is top[0]:
                    continue
                if _ops(job):
                    notes.append(LeftOut("other_face", _ops(job), view.name))
                    other = job
            edge = sum(len(job.bores) for _, job in jobs if not job.main)
            if edge:
                notes.append(LeftOut("edge", edge))
            if top is not None:
                angled = sum(1 for b in top[1].bores if b.angled is not None)
                if angled:
                    notes.append(LeftOut("jig", angled))
            profiles = len(entry.plan.profiles_for(role)) if hasattr(entry.plan, "profiles_for") else 0
            if profiles:                    # November 2026: chamfers, roundovers, coves
                notes.append(LeftOut("profile", profiles))
            designed = sum(len(getattr(view, "designs", ())) for view in views)
            if designed:                    # November 2026: a Formniture design (its own face programs)
                notes.append(LeftOut("design", designed))
            length_axis = part.plane_axes()[0][0]
            view = top[0] if top else None
            sources[part_id] = _Source(f"{part.display_name} · {entry.label}",
                                       view is None or view.u_axis == length_axis,
                                       top[1] if top else None, tuple(notes), other)
    for job in worktops:
        if not job.part_id:
            continue
        if job.areas or job.bores:
            if job.stem.endswith("__bottom"):
                previous = sources.get(job.part_id)
                note = LeftOut("other_face", _ops(job), tr("bottom"))
                if previous is None:       # E++: bolt pockets under a worktop without cut-outs are listed too
                    previous = _Source(job.title.split(" — ")[0], True, None, ())
                sources[job.part_id] = replace(previous, left_out=previous.left_out + (note,), other=job)
                continue
            left_out = sources.get(job.part_id, _Source("", True, None, ())).left_out
            if job.outline and not job.shaped:          # a board's own shape: its row says so ("shape")
                left_out += (LeftOut("mitre"),)
            sources[job.part_id] = _Source(job.title.split(" — ")[0], True, job, left_out)
    return sources


def face_to_sheet(part: SheetPart, source: _Source):
    """E++: the function (u, v) on the face lying up → sheet (x, y), as the part lies on the sheet (turned, band
    thickness taken off, never mirrored); None when the face does not match the part's place in the plan."""
    frame = source.frame() if source is not None else None
    if frame is None:
        return None
    width, height, (left, bottom, right, top) = frame
    saw_u, saw_v = width - left - right, height - bottom - top
    u_along_x = source.length_axis_u != part.rotated
    expected = (saw_u, saw_v) if u_along_x else (saw_v, saw_u)
    if abs(expected[0] - part.size_x) > 0.05 or abs(expected[1] - part.size_y) > 0.05:
        return None

    def point(u: float, v: float) -> tuple[float, float]:
        su, sv = u - left, v - bottom
        if u_along_x:
            return round(part.x + su, 4), round(part.y + sv, 4)
        return round(part.x + saw_v - sv, 4), round(part.y + su, 4)
    return point


def _place_part(placement: Any, source: _Source | None, name: str) -> tuple[SheetPart, str]:
    """A placed part with its top-face operations moved onto the sheet; (part, warning or "")."""
    base = SheetPart(placement.key, source.name if source else name, placement.x, placement.y,
                     placement.size_x, placement.size_y, left_out=source.left_out if source else (),
                     rotated=placement.rotated)
    if source is None or source.frame() is None:
        return base, ""
    point = face_to_sheet(base, source)
    if point is None:
        return replace(base, left_out=base.left_out + (LeftOut("mismatch"),)), \
            tr("{part}: the face does not match the sheet plan; only cut out.", part=placement.key)
    if source.job is None:            # work only underneath (E++: a second side), nothing on top
        return base, ""
    job = source.job
    x0, y0, x1, y1 = base.rect
    bores = []
    for bore in job.bores:
        if bore.angled is not None:
            continue
        bx, by = point(bore.x, bore.y)
        bores.append(replace(bore, x=bx, y=by, name=bore.name))
    areas = [moved for moved in (moved_area(area, point, (x0, y0, x1, y1)) for area in job.areas)
             if moved is not None]
    return replace(base, face=job.title.split(" — ")[-1], bores=tuple(bores), areas=tuple(areas)), ""


def sheet_plan(rows: Iterable[Any], catalog: Any, profile: MachineProfile, sources: dict[str, _Source],
               project_code: str = "", stock: Iterable[Any] = ()) -> tuple[SheetPlan, list[str]]:
    """The router sheets of ``rows`` (cut-list rows with part IDs) and the warnings. December 2026: ``stock``: the
    workshop's pieces cut first (``nesting``: straight cuts then, like the plan on the screen; ``router_catalog``)."""
    from mobilya.domain.production import sheet_id
    from mobilya.services.drilling_export import ascii_name
    from mobilya.services.nesting import nest
    from mobilya.services.nesting import layout_problems
    rows = [row for row in rows if row.part_id]
    gap, trim = router_spacing(profile, catalog.kerf, catalog.trim)
    stock = list(stock)
    free = profile.router_nesting == "free" and not stock
    renested = free or gap > catalog.kerf + EPS or trim > catalog.trim + EPS
    router = replace(catalog, kerf=gap, trim=trim) if renested else catalog
    holes = drop_holes(sources, profile) if free else (lambda *_: [])
    result = nest(rows, router, "free", holes) if free else nest(rows, router, stock=stock, offcut_trim=trim)
    problems = [problem for layout in result.layouts for problem in layout_problems(layout, router.kerf, holes)]
    if problems:            # never: the nesting keeps the gap; a program from such a plan would cut into parts
        raise GcodeError(tr("The router sheets overlap ({problem}); no sheet programs.", problem=problems[0]))
    names = {}
    shaped = {}
    for row in rows:
        for bit in row.part_id.split(","):
            names[bit.strip()] = f"{row.part_name} · {row.cabinet}" if row.cabinet else row.part_name
            if getattr(row, "shape", ""):            # stage BP4: a board cut to a shape from its rectangle
                shaped[bit.strip()] = row.shape
    sheets, warnings = [], []
    for index, layout in enumerate(result.layouts, 1):
        ident = sheet_id(project_code, index)
        stem = f"{ident}__{ascii_name(layout.material)}_{layout.thickness:g}mm"
        if layout.stock_code:               # the operator sees which piece of the rack to put on the machine
            stem += f"__{layout.stock_code}"
        job = SheetJob(index, ident, stem, layout.material, layout.thickness, layout.sheet_length,
                       layout.sheet_width, layout.trim, layout.kerf)
        for placement in layout.placements:
            part, warning = _place_part(placement, sources.get(placement.key), names.get(placement.key,
                                                                                       placement.label))
            if placement.key in shaped:
                from mobilya.domain.bound.outline import KIND_NAMES, kind_name
                kind = shaped[placement.key]
                words = tr("bevelled edge") if kind == "rectangle" else kind_name(kind) if kind in KIND_NAMES                     else kind                           # November 2026: a cabinet board's own shape, in words
                part = replace(part, left_out=part.left_out + (LeftOut("shape", 0, words),))
            job.parts.append(part)
            if warning:
                warnings.append(warning)
        sheets.append(job)
    return SheetPlan(sheets, renested, gap, trim, list(result.oversized), "free" if free else "saw",
                     dict(result.inner)), warnings


def drop_holes(sources: dict, profile: MachineProfile):
    """E++ part-in-part: the through cut-outs of a placed part (sheet coordinates) that the outline endmill cuts, so
    their drop is free for a small part (``nesting.HolesOf``)."""
    tool = contour_tool(profile)

    def holes(key: str, x: float, y: float, size_x: float, size_y: float, rotated: bool) -> list:
        source = sources.get(key)
        if tool is None or source is None or source.job is None:
            return []
        point = face_to_sheet(SheetPart(key, "", x, y, size_x, size_y, rotated=rotated), source)
        if point is None:
            return []
        found = []
        for area in source.job.areas:
            fit = _endmill_for(profile, area.width)
            if area.kind != "cutout" or not area.through or fit is None or fit.number != tool.number:
                continue
            u0, v0, u1, v1 = area.x0, area.y0, area.x1, area.y1
            if area.curved:     # November 2026: a round or elliptic drop: the rectangle inside it, a cutter clear
                hu = (u1 - u0) / 2 / math.sqrt(2) - tool.diameter
                hv = (v1 - v0) / 2 / math.sqrt(2) - tool.diameter
                if hu <= 0 or hv <= 0:
                    continue
                cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
                u0, v0, u1, v1 = cu - hu, cv - hv, cu + hu, cv + hv
            (a, b), (c, d) = point(u0, v0), point(u1, v1)
            found.append((max(min(a, c), x), max(min(b, d), y), min(max(a, c), x + size_x), min(max(b, d), y + size_y)))
        return found
    return holes


def drops(sheet: "SheetJob") -> dict[str, list[tuple[Area, list[str]]]]:
    """E++: ``{worktop ID: [(through cut-out, IDs of the parts inside it)]}``: the cut-outs whose drop holds parts."""
    found: dict[str, list] = {}
    for host in sheet.parts:
        for area in host.areas:
            if area.kind != "cutout" or not area.through:
                continue
            guests = [p.part_id for p in sheet.parts if p is not host and area.x0 - EPS <= p.x and area.y0 - EPS <= p.y
                      and p.x + p.size_x <= area.x1 + EPS and p.y + p.size_y <= area.y1 + EPS]
            if guests:
                found.setdefault(host.part_id, []).append((area, guests))
    return found

# ------------------------------------------------------------------------------------------ program
def _part_contour(w: _Writer, tool: Tool, part: SheetPart, rect: tuple[float, float, float, float],
                  depth: float, hold: str) -> list[str]:
    """The outline of one part, the tool outside it, clockwise (climb-free conventional cut)."""
    profile = w.profile
    r = tool.diameter / 2
    x0, y0, x1, y1 = rect
    corners = [(x0 - r, y0 - r), (x0 - r, y1 + r), (x1 + r, y1 + r), (x1 + r, y0 - r), (x0 - r, y0 - r)]
    thickness = w.job.thickness
    notes = []
    tab_length = profile.tab_width + tool.diameter
    if hold == "onion":
        depth = thickness - profile.skin
        tab_top = None
    else:
        tab_top = thickness - profile.tab_height if profile.tab_height > 0 else None
    w.comment(f"MOBILYA OP CONTOUR PART {part.part_id}" + (" THROUGH" if hold != "onion" else "") +
              f" saw {part.size_x:g}x{part.size_y:g}")
    sides = [(start, end) for start, end in zip(corners, corners[1:])]
    centres_by_side = []
    for start, end in sides:
        length = math.dist(start, end)
        count = 1 if length < 500 else 2
        centres = [length * (i + 1) / (count + 1) for i in range(count)] if length >= tab_length * 3 else []
        centres_by_side.append(centres)
    if tab_top is not None and not any(centres_by_side):
        notes.append(tr("{part} is too small for tabs: hold it or use the onion skin.", part=part.part_id))
    for layer in _depth_steps(depth, tool.stepdown):
        w.rapid_xy(*corners[0])
        w.plunge(w.z(layer))
        tabs = tab_top is not None and layer > tab_top + 1e-9
        for (start, end), centres in zip(sides, centres_by_side):
            if not tabs or not centres:
                w.cut(*end)
                continue
            length = math.dist(start, end)

            def at(distance: float) -> tuple[float, float]:
                t = distance / length
                return start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t
            for centre in centres:
                w.cut(*at(centre - tab_length / 2))
                w.emit(f"G1 Z{w.n(w.z(tab_top))} F{w.feed(tool.plunge)}")
                w.cut(*at(centre + tab_length / 2))
                w.emit(f"G1 Z{w.n(w.z(layer))} F{w.feed(tool.plunge)}")
            w.cut(*end)
        w.retract()
    return notes


def _skin_pass(w: _Writer, tool: Tool, part: SheetPart, rect: tuple[float, float, float, float]) -> None:
    r = tool.diameter / 2
    x0, y0, x1, y1 = rect
    corners = [(x0 - r, y0 - r), (x0 - r, y1 + r), (x1 + r, y1 + r), (x1 + r, y0 - r), (x0 - r, y0 - r)]
    w.comment(f"MOBILYA OP CONTOUR PART {part.part_id} THROUGH skin pass")
    w.rapid_xy(*corners[0])
    w.plunge(w.z(w.job.thickness + w.profile.overcut))
    for point in corners[1:]:
        w.cut(*point)
    w.retract()


def _sheet_operations(w: _Writer, sheet: SheetJob) -> tuple[dict, dict, list, list[str], list[int]]:
    """Drills, milled holes and areas of every part, by tool (as ``gcode.generate`` sorts a face), and the tool
    of every operation had the parts been machined one after the other (for the saved tool changes)."""
    profile, place = w.profile, w.place
    drills: dict[int, list] = {}
    bores: dict[int, list] = {}
    areas: list = []
    warnings: list[str] = []
    natural: list[int] = []
    thickness = sheet.thickness
    contour = contour_tool(profile)
    for part in sheet.cut_order():
        rect = place.rect(*part.rect)
        for bore in part.bores:
            x, y = place.point(bore.x, bore.y)
            depth = thickness + profile.overcut if bore.through else bore.depth
            drill = _drill_for(profile, bore.diameter) if bore.kind == "drill" else None
            if drill is not None:
                drills.setdefault(drill.number, []).append((x, y, depth, bore.through))
                natural.append(drill.number)
            else:
                mill = _endmill_for(profile, bore.diameter)
                if mill is None:
                    warnings.append(tr("No drill or endmill for Ø{diameter} mm: {count} hole(s) left out.",
                                       diameter=f"{bore.diameter:g}", count=1))
                else:
                    bores.setdefault(mill.number, []).append((x, y, bore.diameter, depth, bore.through, bore.name))
                    natural.append(mill.number)
            if bore.counter_diameter and bore.counter_depth:
                mill = _endmill_for(profile, bore.counter_diameter)
                if mill is None:
                    warnings.append(tr("No endmill for the Ø{diameter} mm countersink; countersink by hand.",
                                       diameter=f"{bore.counter_diameter:g}"))
                else:
                    bores.setdefault(mill.number, []).append((x, y, bore.counter_diameter, bore.counter_depth,
                                                              False, tr("countersink")))
                    natural.append(mill.number)
        for area in part.areas:
            area_rect = place.rect(area.x0, area.y0, area.x1, area.y1)
            edges = tuple(abs(a - b) < 1e-6 for a, b in zip(area_rect, rect))
            tool = _endmill_for(profile, area.mill_width)
            if tool is None:
                warnings.append(tr("No endmill fits the {width} mm {name}; it was left out.",
                                   width=f"{area.width:g}", name=area.name))
                continue
            areas.append((tool, area, area_rect, edges, part))
            natural.append(tool.number)
        if contour is not None:
            natural.append(contour.number)
    return drills, bores, areas, warnings, natural


def generate_sheet(sheet: SheetJob, profile: MachineProfile) -> Program:
    """The RS-274 program of one sheet (see the module docstring)."""
    contour = contour_tool(profile)
    if contour is None:
        raise GcodeError(tr("The outline needs an endmill in the tool table."))
    job = sheet.face_job()
    w = _Writer(job, profile)
    tools = {t.number: t for t in profile.tools}
    drills, bores, areas, warnings, natural = _sheet_operations(w, sheet)
    later = {id(area): host for host, items in drops(sheet).items() for area, _ in items}
    deferred = [(area, rect, part) for tool, area, rect, edges, part in areas if id(area) in later]
    areas = [item for item in areas if id(item[1]) not in later]      # E++: drops are cut after the parts in them
    hold = profile.sheet_hold
    order = sheet.cut_order()
    panel = w.place.panel
    w.start()
    w.comment(f"Freeniture sheet program: {sheet.sheet_id} sheet {sheet.index}")
    w.comment(f"Sheet {sheet.length:g}x{sheet.width:g}x{sheet.thickness:g} mm {sheet.material}, "
              f"{len(sheet.parts)} parts, gap {sheet.gap:g}, edge trim {sheet.trim:g} mm")
    w.comment(f"Profile {profile.name}, {profile.dialect}, units {profile.units}, origin {profile.origin} "
              f"of the sheet" + (", mirrored" if profile.mirror else "") + (", turned" if w.place.rotate else ""))
    w.comment(f"Machine area X {w.plain(panel[0])}..{w.plain(panel[2])} Y {w.plain(panel[1])}..{w.plain(panel[3])}, "
              f"Z0 = {'table' if profile.z_zero == 'table' else 'sheet top'}, safe Z {w.plain(w.safe)}")
    w.comment("Hold: " + (f"tabs {profile.tab_width:g} x {profile.tab_height:g} mm, break the parts out"
                          if hold == "tabs" else f"onion skin {profile.skin:g} mm, cut by a last pass: vacuum table"))
    w.comment("!!! DRY-RUN THIS PROGRAM ON YOUR MACHINE FIRST: in the air or with Z raised. "
              "Check tools, offsets, clamps and the origin before cutting. !!!")
    w.comment("Parts (cut out in this order, small first):")
    for number, part in enumerate(order, 1):
        x0, y0, x1, y1 = w.place.rect(*part.rect)
        w.comment(f"{number:>2} {part.part_id} {part.name} {part.size_x:g}x{part.size_y:g} "
                  f"at X{w.plain(x0)} Y{w.plain(y0)}")
        for note in part.left_out:
            w.comment(f"   not here: {note.english()}")
    sequence = tool_sequence(set(drills) | set(bores) | {t.number for t, *_ in areas}, tools, contour.number)
    for number in dict.fromkeys(sequence + [contour.number]):
        tool = tools[number]
        w.comment(f"{tool.label}: S{tool.rpm} plunge {tool.plunge:g}" +
                  (f" feed {tool.feed:g} step {tool.stepdown:g}" if tool.kind == "endmill" else "") + " mm/min")
    w.begin()
    for number in sequence:
        tool = tools[number]
        if number in drills:
            w.use(tool)
            _drill(w, tool, drills[number])
        if number in bores:
            w.use(tool)
            _bore(w, tool, bores[number])
        for area_tool, area, rect, edges, part in areas:
            if area_tool.number != number:
                continue
            w.use(tool)
            depth = sheet.thickness + profile.overcut if area.through else area.depth
            try:
                if area.kind == "cutout":
                    _cutout(w, tool, area, rect, depth)
                else:
                    _mill_area(w, tool, area, rect, edges, depth)
            except GcodeError:
                warnings.append(tr("No endmill fits the {width} mm {name}; it was left out.",
                                   width=f"{area.width:g}", name=area.name))
    w.use(contour)
    depth = sheet.thickness + profile.overcut

    def cut_drops(part: SheetPart) -> None:
        for area, rect, host in deferred:
            if host is part:
                _cutout(w, contour, area, rect, depth, part.part_id)
    for part in order:
        if hold != "onion":
            cut_drops(part)
        warnings += _part_contour(w, contour, part, w.place.rect(*part.rect), depth, hold)
    if hold == "onion":
        for part in order:
            cut_drops(part)
            _skin_pass(w, contour, part, w.place.rect(*part.rect))
    w.finish()
    w.warn(warnings)
    used = sorted(set(sequence) | {contour.number})
    return Program("\n".join(w.lines) + "\n", warnings, used, w.loads, naive_loads(natural))


# ------------------------------------------------------------------------------------------ checks
def _shrunk(rect: tuple[float, float, float, float], eps: float) -> tuple[float, float, float, float] | None:
    x0, y0, x1, y1 = rect[0] + eps, rect[1] + eps, rect[2] - eps, rect[3] - eps
    return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None


def _point_rect(x: float, y: float, rect: tuple[float, float, float, float]) -> float:
    dx = max(rect[0] - x, 0.0, x - rect[2])
    dy = max(rect[1] - y, 0.0, y - rect[3])
    return math.hypot(dx, dy)


def _segment_distance(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    length = dx * dx + dy * dy
    t = 0.0 if length < 1e-12 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / length))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def _crosses(a, b, rect) -> bool:
    """Whether segment a–b passes through the rectangle (Liang–Barsky clipping)."""
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - rect[0]), (dx, rect[2] - a[0]), (-dy, a[1] - rect[1]), (dy, rect[3] - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def _segment_rect(a, b, rect) -> float:
    """Shortest distance between segment a–b and a rectangle (0 when they meet)."""
    if _crosses(a, b, rect):
        return 0.0
    corners = ((rect[0], rect[1]), (rect[0], rect[3]), (rect[2], rect[1]), (rect[2], rect[3]))
    return min(_point_rect(*a, rect), _point_rect(*b, rect), *(_segment_distance(c, a, b) for c in corners))


def _pieces(move: Move, surface: float, eps: float) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """The cutting part of a move as straight pieces (arcs as chords of their sampled points)."""
    if move.kind == "rapid" or (surface - move.start[2] <= eps and surface - move.end[2] <= eps):
        return []
    points = move.points()
    if len(points) == 2:
        return [(points[0][:2], points[1][:2])]
    return [(p[:2], q[:2]) for p, q in zip(points, points[1:]) if surface - min(p[2], q[2]) > eps]


def _uncut_runs(rect: tuple[float, float, float, float], r: float,
                segments: list[tuple[tuple[float, float], tuple[float, float]]]) -> list[float]:
    """Lengths of the stretches of the tool-centre outline that no through cut covers (cyclic)."""
    x0, y0, x1, y1 = rect[0] - r, rect[1] - r, rect[2] + r, rect[3] + r
    corners = [(x0, y0), (x0, y1), (x1, y1), (x1, y0), (x0, y0)]
    gaps: list[list[float]] = []          # [start, end] along the outline, from the first corner
    offset = 0.0
    for start, end in zip(corners, corners[1:]):
        length = math.dist(start, end)
        ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
        covered = []
        for a, b in segments:
            if _segment_distance(a, start, end) > 0.02 or _segment_distance(b, start, end) > 0.02:
                continue
            ta = (a[0] - start[0]) * ux + (a[1] - start[1]) * uy
            tb = (b[0] - start[0]) * ux + (b[1] - start[1]) * uy
            low, high = max(0.0, min(ta, tb)), min(length, max(ta, tb))
            if high > low:
                covered.append((low, high))
        position = 0.0
        for low, high in sorted(covered):
            if low > position + 0.02:
                gaps.append([offset + position, offset + low])
            position = max(position, high)
        if position < length - 0.02:
            gaps.append([offset + position, offset + length])
        offset += length
    merged: list[list[float]] = []
    for gap in gaps:
        if merged and gap[0] - merged[-1][1] <= 0.02:
            merged[-1][1] = gap[1]
        else:
            merged.append(gap)
    if len(merged) > 1 and merged[0][0] <= 0.02 and offset - merged[-1][1] <= 0.02:
        first = merged.pop(0)
        merged[-1][1] += first[1]
    return [high - low for low, high in merged]


def label_box(sheet: "SheetJob", part: SheetPart) -> tuple[float, float, float, float]:
    """E++: where a part's number and ID go (sheet coordinates): the part itself, or, for a worktop with parts in its
    cut-out, the widest strip of the board beside the cut-out, so the label never lies under the parts inside."""
    x0, y0, x1, y1 = part.rect
    for area, _ in drops(sheet).get(part.part_id, []):
        strips = [(x0, y0, area.x0, y1), (area.x1, y0, x1, y1), (x0, y0, x1, area.y0), (x0, area.y1, x1, y1)]
        return max(strips, key=lambda r: (min(r[2] - r[0], r[3] - r[1]), (r[2] - r[0]) * (r[3] - r[1])))
    return x0, y0, x1, y1


def _inside_drop(a, b, hole: tuple[float, float, float, float], reach: float) -> bool:
    """Whether a cut from a to b (tool radius ``reach``) stays inside a drop: no tool disk touches the board around."""
    x0, y0, x1, y1 = hole[0] + reach, hole[1] + reach, hole[2] - reach, hole[3] - reach
    return all(x0 - 1e-6 <= x <= x1 + 1e-6 and y0 - 1e-6 <= y <= y1 + 1e-6 for x, y in (a, b))


@dataclass
class SheetCheck:
    problems: list[str] = field(default_factory=list)
    moves: list[Move] = field(default_factory=list)
    held: dict[str, float] = field(default_factory=dict)    # part ID → length of its tabs (mm), 0 = free

    @property
    def ok(self) -> bool:
        return not self.problems


def validate_sheet(sheet: SheetJob, profile: MachineProfile, text: str) -> SheetCheck:
    """Check a sheet program (see the module docstring); the face rules of ``gcode.validate`` included."""
    job = sheet.face_job()
    base = validate(job, profile, text)
    check = SheetCheck(list(base.problems), base.moves)
    place = Placement.of(job, profile)
    eps = 0.0508 if profile.units == "inch" else 0.001      # the program rounds to 0.0001 in / 0.001 mm
    surface = sheet.thickness if profile.z_zero == "table" else 0.0
    x0, y0, x1, y1 = place.panel
    rects = {p.part_id: place.rect(*p.rect) for p in sheet.parts}
    inner = {pid: _shrunk(rect, 0.01) for pid, rect in rects.items()}
    holes = {host: [place.rect(a.x0, a.y0, a.x1, a.y1) for a, _ in items] for host, items in drops(sheet).items()}
    guests = {guest: host for host, items in drops(sheet).items() for _, ids in items for guest in ids}
    drop_first: dict[str, int] = {}
    contour_last: dict[str, int] = {}
    radius_of = {t.number: t.diameter / 2 for t in profile.tools}
    contour = contour_tool(profile)
    cut_index: dict[str, int] = {}
    last_inside: dict[str, int] = {}
    through: dict[str, list] = {}
    for index, move in enumerate(check.moves):
        pieces = _pieces(move, surface, eps)
        if not pieces:
            continue
        radius = radius_of.get(move.tool, 0.0)
        reach = max(radius - 0.01, 0.0)
        for a, b in pieces:
            for x, y in (a, b):
                if not (x0 - eps <= x - radius and x + radius <= x1 + eps and y0 - eps <= y - radius
                        and y + radius <= y1 + eps):
                    check.problems.append(tr("outside the sheet: X{x} Y{y} ({op})", x=f"{x:.2f}", y=f"{y:.2f}",
                                             op=move.op))
            low_x, high_x = min(a[0], b[0]) - radius, max(a[0], b[0]) + radius
            low_y, high_y = min(a[1], b[1]) - radius, max(a[1], b[1]) + radius
            hit = []
            for pid, rect in inner.items():
                if rect is None or high_x <= rect[0] or low_x >= rect[2] or high_y <= rect[1] or low_y >= rect[3]:
                    continue
                if any(_inside_drop(a, b, hole, reach) for hole in holes.get(pid, ())):
                    continue
                distance = _segment_rect(a, b, rect)
                if distance < reach or (distance == 0.0 and _crosses(a, b, rect)):
                    hit.append(pid)
            if move.op == "CONTOUR":
                if hit:
                    check.problems.append(tr("the outline of {part} cuts into {parts} at X{x} Y{y}", part=move.part,
                                             parts=", ".join(hit), x=f"{b[0]:.2f}", y=f"{b[1]:.2f}"))
            elif len(hit) > 1:
                check.problems.append(tr("a cut crosses parts {parts} at X{x} Y{y} ({op})", parts=", ".join(hit),
                                         x=f"{b[0]:.2f}", y=f"{b[1]:.2f}", op=move.op))
            elif hit:
                last_inside[hit[0]] = index
        if move.op == "CONTOUR" and move.part and surface - max(move.start[2], move.end[2]) >= sheet.thickness - eps:
            cut_index.setdefault(move.part, index)
            through.setdefault(move.part, []).append((move.start[:2], move.end[:2]))
        if move.op == "CONTOUR" and move.part:
            contour_last[move.part] = index
        if move.op == "CUTOUT" and move.part in holes:           # E++: a drop with parts in it, cut late
            drop_first.setdefault(move.part, index)
            last_inside[move.part] = index
    # Separation: the outline offset by the tool radius is cut through all round, except the tabs.
    r = contour.diameter / 2 if contour else 0.0
    tab_length = profile.tab_width + (contour.diameter if contour else 0.0)
    for part in sheet.parts:
        segments = through.get(part.part_id, [])
        runs = _uncut_runs(rects[part.part_id], r, segments)
        held = sum(runs)
        check.held[part.part_id] = held
        if not segments:
            check.problems.append(tr("{part} is never cut out", part=part.part_id))
            continue
        if profile.sheet_hold == "onion" or profile.tab_height <= 0:
            if held > 0.05:
                check.problems.append(tr("{part} is not cut free all round ({length} mm left)", part=part.part_id,
                                         length=f"{held:.1f}"))
        elif any(run > tab_length + 0.05 for run in runs) or len(runs) > 8:
            check.problems.append(tr("{part} is not separated except its tabs ({length} mm uncut)",
                                     part=part.part_id, length=f"{held:.1f}"))
        if last_inside.get(part.part_id, -1) > cut_index.get(part.part_id, 1 << 30):
            check.problems.append(tr("{part} is cut free before all of its operations", part=part.part_id))
        host = guests.get(part.part_id)
        if host is not None and contour_last.get(part.part_id, 1 << 30) > drop_first.get(host, -1):
            check.problems.append(tr("the cut-out of {host} comes free before {part} is cut out", host=host,
                                     part=part.part_id))
    check.problems = list(dict.fromkeys(check.problems))
    return check


def entry_rows(entries: Iterable[Any]) -> list[Any]:
    """Cut-list rows (with IDs) of drilled cabinets, as the model gives them (for "the cabinet in the form")."""
    from dataclasses import asdict
    from mobilya.services.cutlist import from_model
    rows = []
    for entry in entries:
        model = {"label": entry.label, "parameters": asdict(entry.cabinet), "parts": [
            {"valid": True, "solid_count": 1, "thickness_axis": p.thickness_axis, "size_mm": list(p.size),
             "label": p.display_name, "role": p.role, "material": p.material} for p in entry.cabinet.parts()]}
        rows += from_model(model, entry.code)
    return rows


# ------------------------------------------------------------------------------------------ text
def sheet_lines(sheet: SheetJob) -> list[str]:
    """Plain lines for the README: the sheet and its parts in cutting order."""
    lines = [f"{sheet.stem}.nc  {sheet.material} {sheet.thickness:g} mm, {sheet.length:g} x {sheet.width:g}, "
             f"{len(sheet.parts)} parts"]
    for number, part in enumerate(sheet.cut_order(), 1):
        lines.append(f"  {number:>2}. {part.part_id}  {part.name}  {part.size_x:g} x {part.size_y:g}")
        lines += [f"      - {note.text()}" for note in part.left_out]
    return lines
