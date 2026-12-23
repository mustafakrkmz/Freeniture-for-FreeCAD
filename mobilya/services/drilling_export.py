"""Drilling outputs: hole list CSV and CNC drilling files (DXF R12, one file per drilled face).

DXF convention (common for point-to-point CNC and nesting software):
- layer ``OUTLINE``: the face outline, origin at the lower-left corner as drawn in the plan;
- layer ``DRILL_D<dia>_Z<depth>`` or ``DRILL_D<dia>_THROUGH``: one CIRCLE per hole;
- layer ``COUNTERSINK_D<dia>_Z<depth>``: countersink/counterbore circles;
- layer ``POCKET_15DEG``: pocket holes as a LINE from the entry along the drill direction
  (drilled with a pocket-hole jig, not by the CNC);
- layer ``GROOVE_W<width>_Z<depth>``: a milled groove as a closed rectangle (four LINEs).
Layer names are English and ASCII; file names transliterate Turkish letters, so every CAM package reads them.
"""
import csv
from dataclasses import dataclass
import math
from pathlib import Path
import re
from typing import Any, Iterable

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import AXIS_INDEX, DrillingPlan, FaceView, Hole, drilling_plan
from mobilya.domain.production import part_code, production_id
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.gcode import GcodeError
from mobilya.services.machining import (
    DEFAULT_LAYERS, DEFAULT_PROFILE, Area, Bore, FaceJob, MachineProfile, Placement, view_job,
)

CSV_FIELDS = ("cabinet", "part", "face", "no", "purpose", "x", "y", "diameter", "depth", "through",
              "counter_diameter", "counter_depth", "optional", "angle_deg", "file", "part_id")
ASCII = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")  # tezgâh -> tezgah


@dataclass(frozen=True)
class DrilledCabinet:
    label: str
    cabinet: Cabinet
    plan: DrillingPlan
    code: str = ""          # production ID of the cabinet, e.g. "M1-D3" (stage E1); "" = no IDs

    @classmethod
    def of(cls, label: str, cabinet: Cabinet, elevation: float = 0.0, code: str = "", extra: tuple = ()
           ) -> "DrilledCabinet":
        """``extra``: the holes and grooves of bound parts' joints in the cabinet (stage BP3)."""
        cabinet = cabinet.placed(elevation)          # a hung cabinet's sides show their bottom edges (edge banded)
        return cls(label, cabinet, drilling_plan(cabinet, elevation, extra), code)

    def part_id(self, role: str) -> str:
        """``M1-D3-07``; empty without a cabinet code."""
        return production_id("", self.code, part_code(role)) if self.code else ""


@dataclass(frozen=True)
class DrilledBound(DrilledCabinet):
    """Stage BP3: a bound part's drilled copies, read by every drilling output like a cabinet (``cabinet`` has the
    copies as ``parts()``; ``code`` is the bound part's unit, e.g. ``M1-B2``)."""
    joints: str = ""        # what joins it, for the drilling plan's heading

    def part_id(self, role: str) -> str:
        """``M1-B2-01``; empty without a code."""
        from mobilya.domain.production import bound_part_code
        return production_id("", self.code, bound_part_code(role)) if self.code else ""


def ascii_name(text: str) -> str:
    text = text.translate(ASCII)
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_") or "parca"


def _plain_text(text: str) -> str:
    """A text of a DXF R12 file: ASCII only."""
    return "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in text.translate(ASCII))


def _number(value: float) -> str:
    return format(round(value, 3), "g")


def _angle(hole: Hole) -> float:
    if not hole.angled:
        return 90.0
    normal = abs(hole.direction[AXIS_INDEX[hole.face[0]]])
    return round(math.degrees(math.asin(normal)), 2)


def face_file_name(entry: DrilledCabinet, display_name: str, view: FaceView, suffix: str = ".dxf") -> str:
    """``<part ID>__<cabinet>__<part>__<face>.dxf``; the ID (stage E1) only when the cabinet has a code."""
    part_id = entry.part_id(view.role)
    stem = f"{ascii_name(entry.label)}__{ascii_name(display_name)}__{ascii_name(view.name)}"
    return f"{part_id}__{stem}{suffix}" if part_id else f"{stem}{suffix}"


def hole_rows(entries: list[DrilledCabinet]) -> list[dict[str, str]]:
    rows = []
    for entry in entries:
        names = {p.role: p.display_name for p in entry.cabinet.parts()}
        for role in entry.plan.roles():
            for view in entry.plan.face_views(role):
                file_name = face_file_name(entry, names[role], view)
                for number, (u, v, hole) in enumerate(view.points, 1):
                    rows.append({
                        "cabinet": entry.label, "part": names[role], "face": view.name, "no": str(number),
                        "purpose": hole.name, "x": _number(u), "y": _number(v), "diameter": _number(hole.diameter),
                        "depth": _number(hole.depth), "through": tr("yes") if hole.through else tr("no"),
                        "counter_diameter": _number(hole.counter_diameter), "counter_depth": _number(hole.counter_depth),
                        "optional": tr("yes") if hole.optional else tr("no"), "angle_deg": _number(_angle(hole)),
                        "file": file_name, "part_id": entry.part_id(role),
                    })
    return rows


def _write_csv(rows: list[dict[str, str]], target: Path) -> None:
    with target.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def export_hole_csv(entries: list[DrilledCabinet], target: Path) -> str:
    if not target.is_absolute() or target.suffix.lower() != ".csv":
        raise FurnitureError(tr("An absolute .csv output path is required."))
    rows = hole_rows(entries)
    if not rows:
        raise FurnitureError(tr("There are no holes; nothing to export."))
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        _write_csv(rows, target)
    except FileExistsError as exc:
        raise FurnitureError(tr("The CSV file already exists; choose another name.")) from exc
    return str(target)


def _layer_name(profile: MachineProfile, key: str, **values: float) -> str:
    template = profile.layers.get(key, DEFAULT_LAYERS[key])
    return ascii_name(template.format(**{k: _number(v) for k, v in values.items()}))


def _bore_layer(profile: MachineProfile, bore: Bore) -> str:
    if bore.angled is not None:
        return _layer_name(profile, "pocket_hole")
    if bore.kind == "pocket":
        return _layer_name(profile, "pocket_round", d=bore.diameter, z=bore.depth)
    if bore.through:
        return _layer_name(profile, "drill_through", d=bore.diameter)
    return _layer_name(profile, "drill", d=bore.diameter, z=bore.depth)


def _profile_layer(profile: MachineProfile, item) -> str:
    template = profile.layers.get("profile", DEFAULT_LAYERS["profile"])
    return ascii_name(template.replace("{k}", item.kind.upper()).format(s=_number(item.size)))


def design_layer(profile: MachineProfile, cut) -> str:
    """November 2026: the layer of a Formniture design cut: DESIGN_V90_Z5, DESIGN_FLOOR_E12_Z5, DESIGN_E10_ZTHROUGH."""
    template = profile.layers.get("design", DEFAULT_LAYERS["design"])
    tool = f"FLOOR_{cut.tool}" if cut.kind == "floor" else cut.tool
    depth = "THROUGH" if cut.through else _number(cut.depth)
    return ascii_name(template.replace("{t}", tool).replace("{z}", depth))


def _area_layer(profile: MachineProfile, area: Area) -> str:
    key = {"groove": "groove", "cutout": "cutout"}.get(area.kind, "pocket")
    return _layer_name(profile, key, w=area.width, z=area.depth)


def job_dxf(job: FaceJob, profile: MachineProfile = DEFAULT_PROFILE, contours: Iterable[tuple] = (),
            labels: Iterable[tuple] = ()) -> str:
    """DXF R12 text for one face job, placed and named as the machine profile says (mm or inch).

    December 2026, a whole sheet (``sheet_dxf``): ``contours`` are the closed outlines of its parts; the job's own
    rectangle is then the sheet's border, on the layer SHEET. ``labels``: ((rectangle, (line, …)), …), layer LABEL."""
    place = Placement.of(job, profile)
    scale = 1 / 25.4 if profile.units == "inch" else 1
    entities: list[str] = []
    outline = _layer_name(profile, "outline")
    contours = list(contours)
    border = "SHEET" if contours else outline
    layers = {outline, border}

    def at(u: float, v: float) -> tuple[float, float]:
        x, y = place.point(u, v)
        return x * scale, y * scale

    def line(u1: float, v1: float, u2: float, v2: float, layer: str) -> None:
        (x1, y1), (x2, y2) = at(u1, v1), at(u2, v2)
        entities.extend(["0", "LINE", "8", layer, "10", _number(x1), "20", _number(y1), "30", "0",
                         "11", _number(x2), "21", _number(y2), "31", "0"])

    def circle(u: float, v: float, radius: float, layer: str) -> None:
        x, y = at(u, v)
        entities.extend(["0", "CIRCLE", "8", layer, "10", _number(x), "20", _number(y), "30", "0",
                         "40", _number(radius * scale)])

    w, h = job.width, job.height
    edges = ((0, 0, w, 0), (w, 0, w, h), (w, h, 0, h), (0, h, 0, 0))
    if job.outline:      # K+: a mitred worktop: its real outline
        points = list(job.outline)
        edges = tuple((*points[i], *points[(i + 1) % len(points)]) for i in range(len(points)))
    for u1, v1, u2, v2 in edges:
        line(u1, v1, u2, v2, border)
    for points in contours:
        entities.extend(["0", "POLYLINE", "8", outline, "66", "1", "10", "0", "20", "0", "30", "0", "70", "1"])
        for u, v in points:
            x, y = at(u, v)
            entities.extend(["0", "VERTEX", "8", outline, "10", _number(x), "20", _number(y), "30", "0"])
        entities.extend(["0", "SEQEND", "8", outline])
    for rect, texts in labels:
        layers.add("LABEL")
        x0, y0, x1, y1 = place.rect(*rect)
        texts = [_plain_text(text) for text in texts if text]
        height = min([20.0, (y1 - y0) / (2 * len(texts) + 1)] + [(x1 - x0) / len(t) for t in texts])
        for row, text in enumerate(reversed(texts)):
            entities.extend(["0", "TEXT", "8", "LABEL", "10", _number((x0 + (x1 - x0) * 0.05) * scale),
                             "20", _number((y0 + height * (0.5 + 1.5 * row)) * scale), "30", "0",
                             "40", _number(height * scale), "1", text])
    for bore in job.bores:
        layer = _bore_layer(profile, bore)
        layers.add(layer)
        if bore.angled is not None:
            du, dv = bore.angled
            line(bore.x, bore.y, bore.x + du * bore.depth, bore.y + dv * bore.depth, layer)
            continue
        circle(bore.x, bore.y, bore.diameter / 2, layer)
        if bore.counter_diameter:
            counter = _layer_name(profile, "counter", d=bore.counter_diameter, z=bore.counter_depth)
            layers.add(counter)
            circle(bore.x, bore.y, bore.counter_diameter / 2, counter)
    for area in job.areas:
        layer = _area_layer(profile, area)
        layers.add(layer)
        u0, v0, u1, v1 = area.x0, area.y0, area.x1, area.y1
        if area.curved:     # November 2026: a round cut-out as a circle; R12 has no ellipse: a closed polyline
            if area.shape == "round" or abs((u1 - u0) - (v1 - v0)) < 1e-6:
                circle((u0 + u1) / 2, (v0 + v1) / 2, (u1 - u0 + v1 - v0) / 4, layer)
                continue
            entities.extend(["0", "POLYLINE", "8", layer, "66", "1", "10", "0", "20", "0", "30", "0", "70", "1"])
            for u, v in area.oval(0.0, 0.02):
                x, y = at(u, v)
                entities.extend(["0", "VERTEX", "8", layer, "10", _number(x), "20", _number(y), "30", "0"])
            entities.extend(["0", "SEQEND", "8", layer])
            continue
        sides = ((u0, v0, u1, v0), (u1, v0, u1, v1), (u1, v1, u0, v1), (u0, v1, u0, v0))
        if area.angle:
            corners = area.corners()
            sides = tuple((*corners[i], *corners[(i + 1) % 4]) for i in range(4))
        for x1, y1, x2, y2 in sides:
            line(x1, y1, x2, y2, layer)
    for cut in job.designs:             # November 2026: a Formniture design: the tool's centre line, true arcs
        layer = design_layer(profile, cut)
        layers.add(layer)
        entities.extend(["0", "POLYLINE", "8", layer, "66", "1", "10", "0", "20", "0", "30", "0",
                         "70", "1" if cut.closed else "0"])
        for u, v, bulge in cut.vertices:
            x, y = at(u, v)
            entities.extend(["0", "VERTEX", "8", layer, "10", _number(x), "20", _number(y), "30", "0",
                             "42", _number(-bulge if place.mirror else bulge)])
        entities.extend(["0", "SEQEND", "8", layer])
    for item in job.profiles:           # November 2026: the strip an edge profile takes, on its cutter's layer
        layer = _profile_layer(profile, item)
        layers.add(layer)
        u0, v0, u1, v1 = item.x0, item.y0, item.x1, item.y1
        for x1, y1, x2, y2 in ((u0, v0, u1, v0), (u1, v0, u1, v1), (u1, v1, u0, v1), (u0, v1, u0, v0)):
            line(x1, y1, x2, y2, layer)
    table = ["0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", str(len(layers))]
    for index, layer in enumerate(sorted(layers), 1):
        table.extend(["0", "LAYER", "2", layer, "70", "0", "62", str(index % 7 + 1), "6", "CONTINUOUS"])
    table.extend(["0", "ENDTAB", "0", "ENDSEC"])
    x0, y0, x1, y1 = (value * scale for value in place.panel)
    header = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70",
              "1" if profile.units == "inch" else "4",
              "9", "$EXTMIN", "10", _number(x0), "20", _number(y0), "30", "0",
              "9", "$EXTMAX", "10", _number(x1), "20", _number(y1), "30", "0", "0", "ENDSEC"]
    body = ["0", "SECTION", "2", "ENTITIES", *entities, "0", "ENDSEC", "0", "EOF"]
    return "\n".join(header + table + body) + "\n"


def face_dxf(view: FaceView, profile: MachineProfile = DEFAULT_PROFILE) -> str:
    """DXF R12 text for one face as drawn in the plan (u right, v up, mm)."""
    return job_dxf(view_job(view), profile)


README_EN = """FreeCAD Freeniture — CNC drilling files
==================================

Each DXF is one face of one panel, seen from OUTSIDE as in the drilling plan.
The lower-left corner is (0,0); X to the right, Y up, units mm.
File name: <part ID>__<cabinet>__<part>__<face>.dxf
The part ID (e.g. M1-D3-07) is the same as on the cut list, the labels and the drilling plan.

Layers:
  OUTLINE                     face outline
  DRILL_D<dia>_Z<depth>       blind hole (e.g. DRILL_D35_Z13 hinge cup)
  DRILL_D<dia>_THROUGH        through hole
  COUNTERSINK_D<dia>_Z<depth> countersink/counterbore
  POCKET_15DEG                pocket screw (drilled with a jig, not by the CNC)
  GROOVE_W<width>_Z<depth>    milled groove (closed rectangle, e.g. a back panel groove)
  EDGE_<KIND>_<size>          edge profile: the strip of the face a chamfer, roundover or cove takes (closed
                              rectangle; EDGE_CHAMFER_3, EDGE_ROUNDOVER_6, EDGE_COVE_8: cut with that profile cutter)

holes.csv lists every hole (same numbers as the plan) with the part ID.
Check the dimensions against your own fittings catalogue.
"""

README_E3 = """
Machine profile "{name}": origin {placement}, units {units}.
Worktops: <ID>__<worktop>__top.dxf (cut-outs on layer CUTOUT_THROUGH, cut from the decor side) and
<ID>__<worktop>__bottom.dxf (bolt pockets POCKET_D<dia>_Z<depth> and channels POCKET_W<width>_Z<depth>,
routed from below, the face seen from below).
Layer names in this folder: {layers}.

G-code (.nc): one RS-274 program per large face for a 3-axis router ({dialect}). Z0 = {zero}; every rapid
move happens at least {safe} mm above the panel. {edge_holes}
DRY-RUN EVERY PROGRAM ON YOUR MACHINE FIRST (in the air or with Z raised) and check tools, offsets, clamps
and the origin.
SVG (.svg): a preview of each face with its holes, grooves and the tool paths.
"""

# The sentence of README_E3 about edge holes, without and with the edge programs.
EDGE_HOLES_NOTE = ("Edge holes (dowels in panel edges) need a horizontal drilling unit; they are in the DXF and "
                   "holes.csv only.")
EDGE_HOLES_PROGRAMS = "Edge holes: see the edge programs below."
EDGE_HOLES_HORIZONTAL = "Edge holes: see the horizontal drilling programs below."
EDGE_HOLES_BOTH = "Edge holes: see the edge programs and the horizontal drilling programs below."

FORMATS = ("dxf", "sheet_dxf", "gcode", "svg", "sheet", "edge", "horizontal", "flip", "mpr")
VENDOR_FORMATS = ("mpr",)          # stage M: machine makers' own program formats, EXPERIMENTAL

README_EDGE = """
Edge programs (optional): one RS-274 program per drilled panel edge (dowels, minifix bolts, confirmat
pilots), next to the edge's DXF with the same name (.nc). They are for a VERTICAL CLAMP:
  - a straight fence along the machine X axis with an end stop at its left end;
  - stand the panel on edge, THE EDGE TO DRILL ON TOP, level with Z0 (touch Z0 off on the edge);
  - the face named in the program header against the fence (Y0), the end named there against the stop (X0);
  - X runs along the edge from the stop, Y across the edge from the fence.
{offset}Long panels need a clamp at the front of the table where the panel hangs down in front of it.
Drills without a peck setting peck every 2 x their diameter in these programs. Without such a clamp use a
horizontal drilling unit or a jig: the DXF and holes.csv of every edge stay as before.
DRY-RUN EVERY PROGRAM ON YOUR MACHINE FIRST (in the air or with Z raised).
"""

EDGE_OFFSET = "The clamp stands at X{x} Y{y} of the work zero.\n"

README_HORIZONTAL = """
Horizontal drilling programs (optional): one RS-274 program per panel with edge holes, for a HORIZONTAL DRILLING
UNIT (drills lying along X or Y): <part ID>__<cabinet>__<part>__{name}.nc.
  - lay the panel flat with the face named in the program header up, placed like that face's own program (the same
    corner at X0 Y0), so both run without unclamping; hold it by its faces and keep every edge free;
  - Z0 = {zero}; the TIP of each horizontal drill is the controlled point: {offsets};
  - a drill pointing X+ moves towards +X while it drills, so it drills the edge that faces -X (X-, Y+, Y- likewise);
    a drill with several directions is an angle head: the program stops (M0) and says where to turn it;
  - every hole: {clearance} mm outside the edge, down beside the panel to the hole's height, in, straight back out,
    up to the travel height (safe Z + {low} mm the unit reaches below the drill).
Drills of the unit: {drills}.
DRY-RUN EVERY PROGRAM ON YOUR MACHINE FIRST (in the air or with Z raised).
"""
HORIZONTAL_OFFSETS_TABLE = "set its X, Y and Z offsets in the tool table (G43 H<n> applies them)"
HORIZONTAL_OFFSETS_GRBL = "GRBL has no tool table: at every M0 stop set the work offset to the tip of the drill"

README_FANUC = """
FANUC-style ISO programs: each program starts and ends with % and has its own O number (list below); every number
is written with a decimal point (X100. is 100 mm); the dwell G4 P is in milliseconds; tools change with T<n> M06 and
G0 G43 Z.. H<n>; drilling uses G81/G83 with G98. Check the parameters of your control (decimal point input, tool
length offsets) before the first program.
"""
FANUC_NUMBERS = "Program numbers:"

README_FLIP = """
Second side programs (optional): a part with work on both large faces gets a second program,
<sheet ID>__<part ID>__{name}.nc. After the sheet program turn the part over {axis}; push its {corner}
corner (the saw edges) against the stops at X0 Y0 and set Z0 on {zero}. The part keeps the place it had on the
sheet, turned over: the holes land where the drilling plan says, never mirrored. Pocket screws stay with the jig.
"""
FLIP_TURNED = "{sheet}: the sheet is turned on the machine (long side along X); no second side programs for it."
FREE_NEST = ("The router sheets were nested freely (not in saw cuts: small parts in the spaces between large ones{inner}) "
             "with a {gap} mm gap and {trim} mm edge trim, so they differ from the sheet plan in the report.\n")
FREE_INNER = "; {count} parts inside worktop cut-outs, cut out before the cut-out"

README_SHEET_DXF = """
Sheet drawings: one DXF per sheet for your own CAM program, <sheet ID>__<material>_<thickness>mm.dxf, true size, every
part in its place. Layer SHEET: the sheet's border (do not cut it). Layer {outline}: the closed outline every part is cut
out along, at its saw size (edge band taken off): run the cutter OUTSIDE it. Holes, grooves, pockets and cut-outs are on
the same layers as in the per-face files. Layer LABEL: part IDs and names (do not cut them).
The parts are {gap} mm apart and at least {trim} mm from the sheet's edge, for the outline cutter of the machine profile.
{renest}Each part lies with the face that has the most work up; what this drawing does not show is listed under its part.
"""

README_SHEETS = """
Sheet programs (SHEET): one RS-274 program per sheet ({dialect}), the whole sheet drilled, grooved and cut out
in one clamping. File name: <sheet ID>__<material>_<thickness>mm.nc, with an SVG picture of the sheet.
Lay the sheet with its lower-left corner at the machine origin of the profile ({origin}); Z0 = {zero}.
Order: every drill once for the whole sheet, then the endmill for milled holes, grooves and cut-outs, then the
parts are cut out, small parts first and the largest last, the tool outside each part.
Holding the parts: {hold}.
{renest}Each part lies with the face that has the most work up; what is not done on the sheet (the other face,
edge holes, pocket screws) is listed in the program header and below: use the per-face files for it.
DRY-RUN EVERY PROGRAM ON YOUR MACHINE FIRST (in the air or with Z raised).
"""

HOLD_TABS = "tabs {width} x {height} mm (break the parts out, sand the tab marks)"
HOLD_SKIN = "onion skin {skin} mm, cut through by a last pass at the end (needs a vacuum table)"
RENEST = ("The saw plan leaves only {kerf} mm between parts; for the router the sheets were planned again with a "
          "{gap} mm gap and {trim} mm edge trim, so they can differ from the sheet plan in the report.\n")
TIME_TITLE = ("Machine time and tool changes (estimate: feeds as programmed, rapid moves at {rapid} mm/min, "
              "{change} s per tool change + {dwell} s spindle start):")
TIME_TOTAL = ("{programs} programs, {loads} tool loads ({saved} saved: every tool once per program, drills first, "
              "the outline endmill last; holes in a short path), about {minutes} min")
TIME_PROGRAM = "{file}: {loads} tool loads (in drawing order {naive}), {minutes} min"

README_MPR = """
woodWOP MPR (Homag) - EXPERIMENTAL: do not use for production before it has been tried on the machine.
Folder MPR: one woodWOP program per panel side, <part ID>__<cabinet>__<part>__1.mpr and, when the other large
face has work, __2.mpr. Side 1: the face with the most work up (as on its sheet), every vertical hole of that face
(BohrVert), every edge hole (BohrHoriz, for the horizontal drilling unit), grooves and pockets (Tasche) and
worktop cut-outs (contour routing). Side 2: the other face after turning the part over {axis}, never mirrored.
Coordinates: X along the length, Y along the width, (0,0) the left-below corner of the part as woodWOP shows it,
Z0 = the underside (a horizontal hole's ZA is its height above it). Pockets and cut-outs name router tool
T{tool} of your woodWOP tool table; through cut-outs go to Z{overcut}. Pocket screws stay with the jig.
Open every file in woodWOP first and compare it with the drilling plan, then run it in the air or on a scrap board.
Every file was read back and checked against the 3D drilling plan (positions, diameters, depths, faces,
directions) before it was written. Format sources: the HOMAG MPR4x format description and files written by
woodWOP 9 (see the README of Freeniture, stage M).
"""
MPR_FILE = "{file}: {face} up, {count} operations"
MPR_FAILED = "{part}: the woodWOP program failed its check ({problem}); not written."
README_DESIGNS = """Formniture door designs: a front with a design has a program for each face the design cuts (the front seen from the
room, the back seen from behind). Every pass names the cutter of the machine profile's tool table that runs it: the
V cutter of its angle, the ball nose or end mill of its diameter (a smaller end mill runs a pocket's wall and clears its
floor in rings). V lines with square corners lift the cutter out of every corner on their last pass. An opening goes
through: hold the inner piece. A pass whose cutter the table lacks is left out and named under Warnings. The DXF
draws every pass on its own layer (DESIGN_<cutter>_Z<depth>, true arcs).
"""

# Every text of the README; translated when the README is written (listed for the catalogue test).
README_TEXTS = (README_EN, README_E3, EDGE_HOLES_NOTE, EDGE_HOLES_PROGRAMS, README_EDGE, EDGE_OFFSET,
                README_SHEETS, HOLD_TABS, HOLD_SKIN, RENEST, TIME_TITLE, TIME_TOTAL, TIME_PROGRAM,
                EDGE_HOLES_HORIZONTAL, EDGE_HOLES_BOTH, README_HORIZONTAL, HORIZONTAL_OFFSETS_TABLE,
                HORIZONTAL_OFFSETS_GRBL, README_FANUC, FANUC_NUMBERS, README_FLIP, FLIP_TURNED, FREE_NEST, FREE_INNER,
                README_MPR, MPR_FILE, MPR_FAILED)


def _origin_text(origin: str) -> str:
    return {"bottom_left": tr("lower left"), "top_left": tr("upper left"), "bottom_right": tr("lower right"),
            "top_right": tr("upper right")}.get(origin, origin)


def _profile_name(profile: MachineProfile) -> str:
    """The built-in profile keeps its English name in files and G-code; the README shows it translated."""
    return tr("Standard") if profile.name == DEFAULT_PROFILE.name else profile.name


@dataclass(frozen=True)
class ProgramStats:
    """E+: one written program: tool loads (grouped by tool) against one load per change of tool in the order
    of the drawing, and the estimated machine time."""
    file: str
    loads: int
    naive_loads: int
    seconds: float


def duration_text(seconds: float) -> str:
    minutes = round(seconds / 60)
    if minutes < 1:
        return tr("under a minute")
    hours, minutes = divmod(minutes, 60)
    return tr("{hours} h {minutes} min", hours=hours, minutes=minutes) if hours else tr("{minutes} min",
                                                                                         minutes=minutes)


@dataclass(frozen=True)
class CncResult:
    folder: str
    files: int
    warnings: tuple[str, ...] = ()
    sheets: tuple = ()                 # E+: the SheetJobs of the sheet programs (for the sheet pages)
    programs: tuple = ()               # E+: ProgramStats of every program written
    second_sides: tuple = ()           # E++: the FlipJobs of the second-side programs written (for the sheet pages)

    def summary(self) -> str:
        """E+: "12 programs · 31 tool changes (18 saved by grouping the tools) · about 2 h 5 min"."""
        if not self.programs:
            return ""
        loads = sum(p.loads for p in self.programs)
        saved = sum(p.naive_loads for p in self.programs) - loads
        return tr("{programs} programs · {loads} tool changes ({saved} saved by grouping the tools) · machine time "
                  "about {time}", programs=len(self.programs), loads=loads, saved=max(saved, 0),
                  time=duration_text(sum(p.seconds for p in self.programs)))

    def __iter__(self):     # (folder, files) like before stage E3
        return iter((self.folder, self.files))

    def __getitem__(self, index):
        return (self.folder, self.files)[index]

    def __str__(self) -> str:
        return str((self.folder, self.files))


def cabinet_jobs(entries: list[DrilledCabinet]) -> list[FaceJob]:
    jobs = []
    for entry in entries:
        parts = {p.role: p for p in entry.cabinet.parts()}
        for role in entry.plan.roles():
            for view in entry.plan.face_views(role):
                stem = face_file_name(entry, parts[role].display_name, view, "")
                jobs.append(view_job(view, parts[role], stem, entry.part_id(role)))
    return jobs


def worktop_stem(piece, side: str, project_code: str = "") -> str:
    from mobilya.domain.production import worktop_id
    part_id = worktop_id(project_code, piece.role) if project_code else ""
    stem = f"{ascii_name(piece.label)}__{side}"
    return f"{part_id}__{stem}" if part_id else stem


def export_cnc(entries: list[DrilledCabinet], folder: Path, profile: MachineProfile | None = None,
               formats: tuple[str, ...] = ("dxf",), worktops: list[FaceJob] | tuple = (), catalog=None,
               sheet_rows=None, project_code: str = "", boards: list[FaceJob] | tuple = (),
               stock: tuple | list = ()) -> CncResult:
    """Create a NEW folder with one file per face and format, the hole list and a short readme.

    `formats` from FORMATS; `worktops` are worktop face jobs (``machining.worktop_jobs``). Without a
    profile and with DXF only the folder is the same as before stage E3. "sheet" (E+) adds one
    program and SVG per sheet of the router plan of `sheet_rows` (cut-list rows with IDs; default:
    the parts of `entries`), nested with the sheet sizes, kerf and trim of `catalog`. Stage BP1: `boards` are the
    reference faces of the bound parts (``services.bound.face_jobs``): their outline, no holes yet. December 2026:
    `stock`: the workshop's sheets and offcuts the sheet programs and drawings are cut from first.
    """
    from mobilya.services.edge_cnc import edge_jobs, fixture_profile, generate_edge, validate_edge
    from mobilya.services.gcode import generate, machine_time, validate
    from mobilya.services.svg_preview import job_svg
    profile = (profile or DEFAULT_PROFILE).check()
    if not folder.is_absolute():
        raise FurnitureError(tr("An absolute folder path is required."))
    formats = tuple(f for f in FORMATS if f in formats) or ("dxf",)
    if {"sheet", "sheet_dxf"} & set(formats) and catalog is None:
        raise FurnitureError(tr("Sheet programs need the sheet sizes of the catalog."))
    rows = hole_rows(entries)
    jobs = cabinet_jobs(entries) + list(worktops) + list(boards)
    if not rows and not worktops and not boards:
        raise FurnitureError(tr("There are no holes; nothing to export."))
    try:
        folder.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise FurnitureError(tr("The folder already exists; choose another name.")) from exc
    files = 0
    warnings: list[str] = _formniture_notes(entries, formats)
    taken: set[str] = set()
    edges = {edge.job.stem: edge for edge in edge_jobs(entries)} if "edge" in formats else {}
    stats: list[ProgramStats] = []
    for job in jobs:
        stem = job.stem
        copy = 2
        while stem.casefold() in taken:   # two cabinets with the same name
            stem = f"{job.stem}_{copy}"
            copy += 1
        taken.add(stem.casefold())
        outputs: dict[str, str] = {}
        if "dxf" in formats:
            outputs[".dxf"] = job_dxf(job, profile)
        moves = None
        if "gcode" in formats and job.main:
            try:
                program = generate(job, profile)
            except GcodeError as exc:
                warnings.append(f"{job.part_id} {job.title}: {exc}")
            else:
                result = validate(job, profile, program.text)
                if not result.ok:   # never write a program that fails its own checks
                    warnings.append(tr("{face}: the G-code failed its checks ({problem}); not written.",
                                       face=f"{job.part_id} {job.title}", problem=result.problems[0]))
                else:
                    outputs[".nc"] = program.text
                    moves = result.moves
                    stats.append(ProgramStats(f"{stem}.nc", program.loads, program.naive_loads,
                                              machine_time(moves, profile, program.loads)))
                warnings += [f"{job.part_id} {job.title}: {w}" for w in program.warnings]
        edge = edges.get(job.stem) if not job.main else None
        if edge is not None:          # E+: the edge in the vertical clamp
            try:
                program = generate_edge(edge, profile)
            except GcodeError as exc:
                warnings.append(f"{job.part_id} {job.title}: {exc}")
            else:
                result = validate_edge(edge, profile, program.text)
                if not result.ok:
                    warnings.append(tr("{face}: the G-code failed its checks ({problem}); not written.",
                                       face=f"{job.part_id} {job.title}", problem=result.problems[0]))
                else:
                    outputs[".nc"] = program.text
                    stats.append(ProgramStats(f"{stem}.nc", program.loads, program.naive_loads,
                                              machine_time(result.moves, fixture_profile(profile), program.loads)))
                    warnings += [f"{job.part_id} {job.title}: {w}" for w in program.warnings]
                    if "svg" in formats:
                        outputs[".svg"] = job_svg(edge.job, fixture_profile(profile), result.moves)
        if "svg" in formats and ".svg" not in outputs:
            outputs[".svg"] = job_svg(job, profile, moves)
        for suffix, text in outputs.items():
            with (folder / f"{stem}{suffix}").open("x", encoding="ascii" if suffix != ".svg" else "utf-8",
                                                    newline="\n") as stream:
                stream.write(text)
            files += 1
    horizontal_text = ""
    if "horizontal" in formats:      # E++: the horizontal drilling unit
        horizontal_files, horizontal_text = _export_horizontal(entries, folder, profile, formats, taken, warnings,
                                                               stats)
        files += horizontal_files
    sheets: list = []
    flips: list = []
    sheet_text = ""
    if {"sheet", "sheet_dxf"} & set(formats):       # one plan for the programs and the drawings
        sources, plan = _router_plan(entries, profile, worktops, catalog, sheet_rows, project_code, warnings,
                                     stock)
    if "sheet_dxf" in formats:
        sheet_text, sheet_files = _export_sheet_drawings(entries, folder, profile, catalog, sources, plan, boards)
        files += sheet_files
    if "sheet" in formats:
        sheets, program_text, sheet_files, flips = _export_sheets(folder, profile, catalog, sources, plan, warnings,
                                                                  stats, "flip" in formats)
        sheet_text += program_text
        files += sheet_files
    mpr_text = ""
    if "mpr" in formats:              # stage M: woodWOP MPR files (EXPERIMENTAL), in their own folder
        mpr_files, mpr_text = _export_mpr(entries, worktops, folder, profile, warnings)
        files += mpr_files
    numbers = _number_programs(folder, stats) if profile.dialect == "fanuc" else []
    if rows:
        _write_csv(rows, folder / "holes.csv")
    text = tr(README_EN)
    if profile != DEFAULT_PROFILE or formats != ("dxf",) or worktops or boards:
        layers = ", ".join(f"{key}={value}" for key, value in profile.layers.items())
        placement = [_origin_text(profile.origin)]
        placement += [tr("mirrored")] if profile.mirror else []
        placement += [tr("long side along X")] if profile.long_x else []
        text += tr(README_E3, name=_profile_name(profile), placement=", ".join(placement),
                   units=tr("millimetres") if profile.units == "mm" else tr("inches"), layers=layers,
                   dialect=profile.dialect,
                   zero=tr("machine table (spoilboard)") if profile.z_zero == "table" else tr("top of the panel"),
                   safe=f"{profile.safe_z:g}",
                   edge_holes=tr(_edge_holes_sentence(formats)))
    if "edge" in formats:
        offset = tr(EDGE_OFFSET, x=f"{profile.edge_x:g}", y=f"{profile.edge_y:g}") \
            if profile.edge_x or profile.edge_y else ""
        text += tr(README_EDGE, offset=offset)
    text += horizontal_text
    text += sheet_text
    text += mpr_text
    if any(job.designs for job in jobs):        # November 2026: Formniture door designs
        text += "\n" + tr(README_DESIGNS)
    if numbers:
        text += tr(README_FANUC) + tr(FANUC_NUMBERS) + "\n" + "\n".join(f"  {n}  {f}" for n, f in numbers) + "\n"
    if stats:
        text += _time_section(stats, profile)
    if warnings:
        text += "\n" + tr("Warnings:") + "\n" + "\n".join(f"  - {w}" for w in warnings) + "\n"
    (folder / "README.txt").write_text(text, encoding="utf-8")
    return CncResult(str(folder), files, tuple(warnings), tuple(sheets), tuple(stats), tuple(flips))


def _formniture_notes(entries: list[DrilledCabinet], formats: tuple[str, ...] = ()) -> list[str]:
    """November 2026: the Formniture designs of the fronts are in the face programs (NC, DXF, SVG, MPR); the sheet
    programs cut such a front out only, so each one is named when sheet programs are written."""
    if "sheet" not in formats:
        return []
    from mobilya.domain.formniture_link import design_name
    notes = []
    for entry in entries:
        machined = getattr(entry.cabinet, "front_machining", dict)()     # bound parts, the canvas: no fronts
        if not machined:
            continue
        names = {p.role: p.display_name for p in entry.cabinet.parts()}
        texts = entry.cabinet.overrides_by_role()
        for role in machined:
            notes.append(tr("{cabinet} {part}: its Formniture design ({name}) is not in the sheet program; mill it "
                            "with the front's own program after cutting it out.", cabinet=entry.label,
                            part=names[role], name=design_name(texts[role]["design"])))
    return notes


def _export_mpr(entries, worktops, folder: Path, profile: MachineProfile, warnings: list[str]) -> tuple[int, str]:
    """Stage M: the woodWOP MPR files of every panel side, each part read back and checked against its 3D plan before
    it is written (``woodwop_check``); (files, README section)."""
    from mobilya.services.flip_cnc import axis_text
    from mobilya.services.woodwop import part_sides, write_mpr
    from mobilya.services.woodwop_check import check_part, truths
    sides = part_sides(entries, worktops, profile)
    plans = truths(entries, worktops, profile)
    groups: dict = {}
    for side in sides:
        groups.setdefault(side.key, []).append(side)
    target = folder / "MPR"
    files, lines, taken = 0, [], set()
    for key, group in groups.items():
        group.sort(key=lambda s: s.side)
        texts = [write_mpr(side, profile).encode("ascii") for side in group]
        problems = check_part(plans[key], texts, profile.flip_axis) if key in plans else ["no plan"]
        if problems:              # never write a program that fails its own check
            warnings.append(tr(MPR_FAILED, part=group[0].title, problem=problems[0]))
            continue
        target.mkdir(exist_ok=True)
        for side, data in zip(group, texts):
            stem, copy = side.stem, 2
            while stem.casefold() in taken:
                stem = f"{side.stem}_{copy}"
                copy += 1
            taken.add(stem.casefold())
            with (target / f"{stem}.mpr").open("xb") as stream:
                stream.write(data)
            files += 1
            lines.append("  " + tr(MPR_FILE, file=f"MPR/{stem}.mpr", face=side.face, count=side.operations))
            warnings += [f"{side.title}: {w}" for w in side.warnings]
    text = tr(README_MPR, axis=axis_text(profile.flip_axis), tool=profile.mpr_tool, overcut=f"{-profile.overcut:g}")
    return files, text + ("\n".join(lines) + "\n" if lines else "")


def _edge_holes_sentence(formats: tuple[str, ...]) -> str:
    """The README_E3 sentence about edge holes for the chosen formats (unchanged without the E++ formats)."""
    if "horizontal" in formats:
        return EDGE_HOLES_BOTH if "edge" in formats else EDGE_HOLES_HORIZONTAL
    return EDGE_HOLES_PROGRAMS if "edge" in formats else EDGE_HOLES_NOTE


def _number_programs(folder: Path, stats: list[ProgramStats]) -> list[tuple[str, str]]:
    """E++ FANUC: every program of the folder gets its own O number, O1001, O1002… in the order written."""
    from mobilya.services.gcode import FANUC_PROGRAM
    numbers = []
    for index, item in enumerate(stats, 1):
        number = f"O{1000 + index:04d}"
        path = folder / item.file
        text = path.read_text(encoding="ascii")
        lines = text.split("\n")
        if len(lines) > 1 and lines[0] == "%" and lines[1] == FANUC_PROGRAM:
            lines[1] = number
            path.write_text("\n".join(lines), encoding="ascii", newline="\n")
            numbers.append((number, item.file))
    return numbers


def _export_horizontal(entries, folder: Path, profile: MachineProfile, formats, taken: set[str], warnings: list[str],
                       stats: list[ProgramStats]) -> tuple[int, str]:
    """E++: one program (and SVG) per panel with edge holes for the horizontal drilling unit; (files, README)."""
    from mobilya.services.gcode import machine_time
    from mobilya.services.horizontal_cnc import (
        generate_horizontal, horizontal_jobs, horizontal_svg, validate_horizontal,
    )
    files = 0
    for hjob in horizontal_jobs(entries):
        stem, copy = hjob.job.stem, 2
        while stem.casefold() in taken:
            stem = f"{hjob.job.stem}_{copy}"
            copy += 1
        taken.add(stem.casefold())
        title = f"{hjob.job.part_id} {hjob.job.title.split(' — ')[0]}".strip()
        try:
            program = generate_horizontal(hjob, profile)
        except GcodeError as exc:
            warnings.append(f"{title}: {exc}")
            continue
        check = validate_horizontal(hjob, profile, program.text)
        if not check.ok:            # never write a program that fails its own checks
            warnings.append(tr("{face}: the G-code failed its checks ({problem}); not written.", face=title,
                               problem=check.problems[0]))
            continue
        warnings += [f"{title}: {w}" for w in program.warnings]
        outputs = {".nc": program.text}
        if "svg" in formats:
            outputs[".svg"] = horizontal_svg(hjob, profile, check.moves)
        for suffix, text in outputs.items():
            with (folder / f"{stem}{suffix}").open("x", encoding="ascii" if suffix == ".nc" else "utf-8",
                                                    newline="\n") as stream:
                stream.write(text)
            files += 1
        stats.append(ProgramStats(f"{stem}.nc", program.loads, program.naive_loads,
                                  machine_time(check.moves, profile, program.loads)))
    drills = ", ".join(drill.label for drill in profile.horizontal)
    text = tr(README_HORIZONTAL, name=ascii_name(tr("Horizontal drilling")),
              zero=tr("machine table (spoilboard)") if profile.z_zero == "table" else tr("top of the panel"),
              offsets=tr(HORIZONTAL_OFFSETS_GRBL if profile.dialect == "grbl" else HORIZONTAL_OFFSETS_TABLE),
              clearance=f"{profile.horizontal_clearance:g}", low=f"{profile.horizontal_low:g}", drills=drills)
    return files, text


def _time_section(stats: list[ProgramStats], profile: MachineProfile) -> str:
    """E+: README lines with the tool changes and the estimated time of every program."""
    loads = sum(s.loads for s in stats)
    naive = sum(s.naive_loads for s in stats)
    seconds = sum(s.seconds for s in stats)
    lines = ["", tr(TIME_TITLE, rapid=f"{profile.rapid_feed:g}", change=f"{profile.tool_change_time:g}",
                    dwell=f"{profile.dwell:g}"),
             "  " + tr(TIME_TOTAL, programs=len(stats), loads=loads, saved=naive - loads,
                       minutes=round(seconds / 60)),
             ""]
    for item in stats:
        lines.append("  " + tr(TIME_PROGRAM, file=item.file, loads=item.loads, naive=item.naive_loads,
                               minutes=f"{item.seconds / 60:.1f}"))
    return "\n".join(lines) + "\n"


def _router_plan(entries, profile: MachineProfile, worktops, catalog, sheet_rows, project_code: str,
                 warnings: list[str], stock=()) -> tuple[dict, Any]:
    """The parts' faces and the router sheets they lie on, for the sheet programs and the sheet drawings."""
    from mobilya.services.sheet_cnc import entry_rows, part_sources, sheet_plan
    rows = list(sheet_rows) if sheet_rows is not None else entry_rows(entries)
    sources = part_sources(entries, worktops)
    plan, problems = sheet_plan(rows, catalog, profile, sources, project_code, stock)
    warnings += problems
    warnings += [tr("Part that does not fit on a sheet: {part}", part=part) for part in plan.oversized]
    return sources, plan


def _renest_text(catalog, plan) -> str:
    """Why the router sheets differ from the saw plan ("" when they do not)."""
    if plan.method == "free":       # E++
        inner = tr(FREE_INNER, count=len(plan.inner)) if plan.inner else ""
        return tr(FREE_NEST, inner=inner, gap=f"{plan.gap:g}", trim=f"{plan.trim:g}")
    return tr(RENEST, kerf=f"{catalog.kerf:g}", gap=f"{plan.gap:g}", trim=f"{plan.trim:g}") if plan.renested else ""


def _export_sheet_drawings(entries, folder: Path, profile: MachineProfile, catalog, sources: dict, plan,
                           boards) -> tuple[str, int]:
    """December 2026: one DXF per sheet with every part in its place; (README section, file count)."""
    from mobilya.services.sheet_dxf import drawing_lines, drawn_parts, plain_faces, sheet_dxf
    plain = plain_faces(entries, boards)
    lines = []
    for sheet in plan.sheets:
        parts = drawn_parts(sheet, sources, plain)
        with (folder / f"{sheet.stem}.dxf").open("x", encoding="ascii", newline="\n") as stream:
            stream.write(sheet_dxf(sheet, parts, profile))
        lines += drawing_lines(sheet, parts)
    text = tr(README_SHEET_DXF, outline=_layer_name(profile, "outline"), gap=f"{plan.gap:g}", trim=f"{plan.trim:g}",
              renest=_renest_text(catalog, plan))
    return text + "\n".join(lines) + "\n", len(plan.sheets)


def _export_sheets(folder: Path, profile: MachineProfile, catalog, sources: dict, plan, warnings: list[str],
                   stats: list[ProgramStats], flip: bool = False) -> tuple[list, str, int, list]:
    """E+: the sheet programs and pictures; (sheets written, README section, file count, second sides written).

    E++ ``flip``: a second-side program for every part with work on its other large face (``flip_cnc``)."""
    from mobilya.services.sheet_cnc import generate_sheet, sheet_lines, validate_sheet
    from mobilya.services.gcode import machine_time
    from mobilya.services.svg_preview import sheet_svg
    written, files, lines = [], 0, []
    for sheet in plan.sheets:
        try:
            program = generate_sheet(sheet, profile)
        except GcodeError as exc:
            warnings.append(f"{sheet.sheet_id}: {exc}")
            continue
        check = validate_sheet(sheet, profile, program.text)
        if not check.ok:            # never write a program that fails its own checks
            warnings.append(tr("{face}: the G-code failed its checks ({problem}); not written.",
                               face=sheet.sheet_id, problem=check.problems[0]))
            continue
        warnings += [f"{sheet.sheet_id}: {w}" for w in program.warnings]
        with (folder / f"{sheet.stem}.nc").open("x", encoding="ascii", newline="\n") as stream:
            stream.write(program.text)
        with (folder / f"{sheet.stem}.svg").open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(sheet_svg(sheet, profile, check.moves))
        files += 2
        written.append(sheet)
        stats.append(ProgramStats(f"{sheet.stem}.nc", program.loads, program.naive_loads,
                                  machine_time(check.moves, profile, program.loads)))
        lines += sheet_lines(sheet)
    flips = _export_flips(written, sources, folder, profile, warnings, stats) if flip else []
    hold = (tr(HOLD_TABS, width=f"{profile.tab_width:g}", height=f"{profile.tab_height:g}")
            if profile.sheet_hold == "tabs" else tr(HOLD_SKIN, skin=f"{profile.skin:g}"))
    renest = _renest_text(catalog, plan)
    text = tr(README_SHEETS, dialect=profile.dialect, origin=_origin_text(profile.origin),
              zero=tr("machine table (spoilboard)") if profile.z_zero == "table" else tr("top of the sheet"),
              hold=hold, renest=renest)
    text += "\n".join(lines) + "\n" if lines else ""
    if flip:
        from mobilya.services.flip_cnc import axis_text, flip_lines
        text += tr(README_FLIP, name=ascii_name(tr("second side")), axis=axis_text(profile.flip_axis),
                   corner=_origin_text(profile.origin),
                   zero=tr("machine table (spoilboard)") if profile.z_zero == "table" else tr("its new top face"))
        text += "\n".join(flip_lines(flips, profile)) + "\n" if flips else ""
        files += 2 * len(flips)
    return written, text, files, flips


def _export_flips(sheets: list, sources: dict, folder: Path, profile: MachineProfile, warnings: list[str],
                  stats: list[ProgramStats]) -> list:
    """E++: the second-side program and SVG of every part with work underneath, on the sheets written."""
    from mobilya.services.flip_cnc import flip_profile, generate_flip, second_sides, validate_flip
    from mobilya.services.gcode import machine_time
    from mobilya.services.svg_preview import job_svg
    name = ascii_name(tr("second side"))
    flat = []
    for sheet in sheets:
        if Placement.of(sheet.face_job(), profile).rotate:
            warnings.append(tr(FLIP_TURNED, sheet=sheet.sheet_id))
            continue
        flat.append(sheet)
    written = []
    for flip in second_sides(flat, sources, profile, lambda sheet, part: f"{sheet.sheet_id}__{part.part_id}__{name}"):
        try:
            program = generate_flip(flip, profile)
        except GcodeError as exc:
            warnings.append(f"{flip.part_id}: {exc}")
            continue
        check = validate_flip(flip, profile, program.text)
        if not check.ok:
            warnings.append(tr("{face}: the G-code failed its checks ({problem}); not written.",
                               face=f"{flip.part_id} {flip.face}", problem=check.problems[0]))
            continue
        warnings += [f"{flip.part_id} {flip.face}: {w}" for w in program.warnings]
        with (folder / f"{flip.job.stem}.nc").open("x", encoding="ascii", newline="\n") as stream:
            stream.write(program.text)
        with (folder / f"{flip.job.stem}.svg").open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(job_svg(flip.job, flip_profile(profile), check.moves))
        stats.append(ProgramStats(f"{flip.job.stem}.nc", program.loads, program.naive_loads,
                                  machine_time(check.moves, profile, program.loads)))
        written.append(flip)
    return written


def read_dxf_entities(text: str) -> list[dict[str, str]]:
    """Minimal DXF reader for tests and sanity checks: entities with their group codes."""
    lines = [line.strip() for line in text.splitlines()]
    pairs = list(zip(lines[0::2], lines[1::2]))
    entities, current, in_entities = [], None, False
    for code, value in pairs:
        if code == "2" and value == "ENTITIES":
            in_entities = True
            continue
        if not in_entities:
            continue
        if code == "0":
            if current:
                entities.append(current)
            current = {"type": value} if value in ("LINE", "CIRCLE") else None
            if value == "ENDSEC":
                break
        elif current is not None:
            current[code] = value
    return entities
