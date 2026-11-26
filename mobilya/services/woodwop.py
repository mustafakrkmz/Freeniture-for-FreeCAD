"""woodWOP MPR programs for Homag machines (stage M) — EXPERIMENTAL until tried on a real machine.

One MPR file per panel side: ``<part ID>__<cabinet>__<part>__1.mpr`` with the face that has the most work
up (the same face that lies up in the sheet and horizontal programs) and every edge hole (``BohrHoriz``),
and ``…__2.mpr`` for the other large face when it has work, after turning the part over. Worktops: the
top face (cut-outs) and the bottom face (bolt pockets) the same way. Pure Python: no FreeCAD, no Qt.

What the format is taken from (no syntax without a source):

- HOMAG, "woodWOP MPR4x Format" (MPR file description, valid from woodWOP 5.0.880): file blocks ``[H``,
  ``[001``, contours ``]n`` with ``$E`` elements (KP, KL), macros ``<id \\name\\`` with ``KEY="value"``
  rows, ``!`` at the end; macros 100 WerkStck (LA, BR, DI), 101 comment (KM), 102 BohrVert (XA, YA, BM
  LS/LSL, TI, DU), 103 BohrHoriz (XA, YA, ZA, BM XP/XM/YP/YM, TI, DU), 105 contour routing (EA, EE, MDA,
  MDE, RK WRKL, EM, RI, TNO, ZA), 112 Tasche (centre XA/YA, LA along X, BR along Y, RD, TI, T_); the
  workpiece coordinate system 00 at X0 Y0 Z0 (left below), X along the length L, Y along the width B.
- Files written by woodWOP 9.0.152 and 82 shop programs (github.com/Svi-ra/CNC-fitting, Examples/): the
  header keys used here, ``\\WerkStck\\`` spelling, ``BohrHoriz`` with ``XA="0" BM="XP"`` on the left
  edge (XP drills towards +X), a second side as its own program of the part turned over.
- November 2026, the Formniture door designs: the same description, contour elements KA (circle arc: end point X,
  Y, centre I, J, radius R, DS 0/1 clockwise/anticlockwise up to 180°, 2/3 beyond) and contour routing RK=NOWRK (the
  tool runs on the programmed line) with ZA the tool's Z; one contour and one routing per pass and depth.
- Z: 0 is the underside, D the top face (the format's XZ coordinate systems A0/A2 at Z=0/Z=D; the
  pocket's default Z reference is the thickness); a horizontal hole's ZA is its height above the
  underside. Lines end with CR LF; only ASCII is written.

Choices that need the machine to confirm them are listed in ``CHECK_ON_MACHINE`` (the README and the
Homag test sheet repeat them). ``woodwop_check`` reads the files back independently.
"""
from dataclasses import dataclass, field, replace
from typing import Any, Iterable

from mobilya.i18n import tr
from mobilya.services.machining import (
    DEFAULT_PROFILE, FaceJob, MachineProfile, Placement, profile_warnings, square_area, view_job,
)

SOURCES = (
    "HOMAG woodWOP MPR4x format description (woodWOP 5.0.880 and later), German original and an English "
    "translation: https://raw.githubusercontent.com/Svi-ra/CNC-fitting/HEAD/Docs/homag-mpr4x-format-us_compress.md",
    "MPR files written by woodWOP 9.0.152: https://github.com/Svi-ra/CNC-fitting/tree/HEAD/Examples/WoodWop_export",
    "82 shop MPR programs incl. second sides (15_1.MPR / 15_2.MPR): "
    "https://github.com/Svi-ra/CNC-fitting/tree/HEAD/Examples/PAL_8681_SM_Alb_Diamant",
)
# What only a real machine can confirm (README, test sheet).
CHECK_ON_MACHINE = (
    "ZA of BohrHoriz is read as the height above the underside (Z=0 underside, Z=D top face)",
    "through cut-outs: contour routing with RK=WRKL on a counter-clockwise contour, down to ZA = -overcut",
    "pockets and grooves: Tasche with corner radius RD=0 (the tool's radius stays in the corners) and the "
    "router tool number T_ / TNO from the machine profile",
    "blank lines between blocks are written as a single space, as in the shop programs",
    "through holes: BohrVert BM=LSL with TI = the panel thickness, as woodWOP's own files write them; check that the "
    "machine adds its through-drilling allowance (the G-code goes the profile's overcut deeper): a hole left with a "
    "skin underneath does not seat a confirmat head or a screw",
    "Formniture door designs: contour routing RK=NOWRK along contours with arcs (KA, centre I/J absolute, DS), ZA = "
    "the tip's height above the underside, TNO = the machine profile's tool number of the V cutter, ball nose or "
    "end mill: give those tools the same numbers in woodWOP's tool database; V corners stay round here (no lift)",
)
EDGE_RUN = 10.0                 # a groove or pocket that runs out at an edge goes this far past it (no corner left)
VENDOR = replace(DEFAULT_PROFILE, long_x=True)     # X along the long side, (0,0) left below, never mirrored
CRLF = "\r\n"


@dataclass(frozen=True)
class VHole:
    """A vertical hole from the top face (machine coordinates of the program, mm)."""
    x: float
    y: float
    diameter: float
    depth: float
    through: bool = False
    name: str = ""


@dataclass(frozen=True)
class HHole:
    """A horizontal hole: entry point on the edge, height above the underside, drilling direction."""
    x: float
    y: float
    z: float
    diameter: float
    depth: float
    direction: str             # "X+" | "X-" | "Y+" | "Y-": where the drill moves while drilling
    name: str = ""


@dataclass(frozen=True)
class VRect:
    kind: str                  # "groove" | "pocket" | "cutout"
    x0: float
    y0: float
    x1: float
    y1: float
    depth: float
    through: bool = False
    name: str = ""
    shape: str = "rect"        # November 2026: a cut-out "round" or "ellipse", inscribed in the rectangle


@dataclass(frozen=True)
class VRound:
    """A round pocket (worktop bolt pocket) milled from the top face."""
    x: float
    y: float
    diameter: float
    depth: float
    name: str = ""


@dataclass(frozen=True)
class VRoute:
    """November 2026: one pass of a Formniture design along a contour, at one depth (machine coordinates, mm)."""
    points: tuple              # ((x, y, bulge), …): the bulge of the piece to the next point (> 0 anticlockwise)
    depth: float               # the tip below the top face
    tool: int                  # the machine profile's tool number
    through: bool = False
    name: str = ""


@dataclass(frozen=True)
class PartSide:
    stem: str                  # file name without ".mpr"
    part_id: str
    title: str                 # "Left side · Kitchen 1"
    side: int                  # 1: the face with the most work up (and the edge holes); 2: turned over
    face: str                  # the face lying up ("Right face (inner)")
    length: float              # L along X
    width: float               # B along Y
    thickness: float           # D
    material: str
    vertical: tuple[VHole, ...] = ()
    horizontal: tuple[HHole, ...] = ()
    rects: tuple[VRect, ...] = ()
    rounds: tuple[VRound, ...] = ()
    jig: int = 0               # pocket screws on this face (drilled with the jig)
    other_stem: str = ""       # the other side's program
    flip_axis: str = "x"
    warnings: tuple[str, ...] = field(default_factory=tuple)
    key: tuple = ()            # which part: (entry index, role) or ("worktop", ID) — the sides of a part share it
    routes: tuple[VRoute, ...] = ()    # November 2026: a Formniture design

    @property
    def operations(self) -> int:
        return len(self.vertical) + len(self.horizontal) + len(self.rects) + len(self.rounds) + len(self.routes)


# ------------------------------------------------------------------------------------------ building
def _ops(job: FaceJob | None) -> int:
    return 0 if job is None else sum(1 for b in job.bores if b.angled is None) + len(job.areas) + len(job.designs)


def design_routes(job: FaceJob, point, profile: MachineProfile) -> tuple[list[VRoute], list[str]]:
    """November 2026: the routes of a face's Formniture design under ``point`` (face → program), and the warnings: the
    same tool paths as the NC programs (``design_cnc``) without the V cutter's corner lifts."""
    from mobilya.services.design_cnc import design_jobs
    if not job.designs:
        return [], []
    jobs, warnings = design_jobs(job, profile)
    (ax, ay), (bx, by), (cx, cy) = point(0.0, 0.0), point(1.0, 0.0), point(0.0, 1.0)
    mirrored = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) < 0
    routes = []
    for design in jobs:
        for stroke in design.strokes:
            level = stroke.points[0][2]
            points: list = []
            for u, v, depth, bulge in stroke.points:
                if abs(depth - level) > 1e-9:
                    continue                    # a corner lift: not in woodWOP (the corner stays round)
                x, y = point(u, v)
                here = (round(x, 4), round(y, 4), -bulge if mirrored else bulge)
                if points and abs(points[-1][0] - here[0]) < 0.005 and abs(points[-1][1] - here[1]) < 0.005:
                    points[-1] = (points[-1][0], points[-1][1], here[2])
                    continue
                points.append(here)
            if len(points) >= 2:
                routes.append(VRoute(tuple(points), level, design.tool.number, stroke.through, design.name))
    if any(d.cut.sharp for d in jobs):
        warnings.append(tr("The square corners of the Formniture V lines are not in the woodWOP program: they stay "
                           "round there; use the NC program for square corners."))
    return routes, warnings


def _direction(vector: tuple[float, float]) -> str:
    mx, my = vector
    if abs(mx) > 0.5:
        return "X+" if mx > 0 else "X-"
    return "Y+" if my > 0 else "Y-"


def _side(job: FaceJob, point, rect, size: tuple[float, float], side: int, stem: str, title: str,
          edge_holes: Iterable[HHole] = (), flip_axis: str = "x", warnings: tuple[str, ...] = (),
          profile: MachineProfile = DEFAULT_PROFILE) -> PartSide:
    """A FaceJob as one MPR side: ``point`` maps face (u, v) to the program's (X, Y), ``rect`` a rectangle."""
    vertical, rounds, rects, jig = [], [], [], 0
    for bore in job.bores:
        if bore.angled is not None:
            jig += 1
            continue
        x, y = point(bore.x, bore.y)
        if bore.kind == "pocket":
            rounds.append(VRound(round(x, 3), round(y, 3), bore.diameter, bore.depth, bore.name))
            continue
        depth = job.thickness if bore.through else bore.depth
        vertical.append(VHole(round(x, 3), round(y, 3), bore.diameter, depth, bore.through, bore.name))
        if bore.counter_diameter and bore.counter_depth:
            vertical.append(VHole(round(x, 3), round(y, 3), bore.counter_diameter, bore.counter_depth, False,
                                  tr("countersink")))
    for area in map(square_area, job.areas):
        if area is None:            # F02: MPR pockets are written unturned; a slanted one fails the part's check
            continue
        x0, y0, x1, y1 = rect(area.x0, area.y0, area.x1, area.y1)
        depth = job.thickness if area.through else area.depth
        rects.append(VRect(area.kind, round(x0, 3), round(y0, 3), round(x1, 3), round(y1, 3), depth, area.through,
                           area.name, area.shape))
    length, width = size
    routes, notes = design_routes(job, point, profile)
    return PartSide(stem, job.part_id, title, side, job.title.split(" — ")[-1], round(length, 3), round(width, 3),
                    job.thickness, job.material, tuple(vertical), tuple(edge_holes), tuple(rects), tuple(rounds), jig,
                    flip_axis=flip_axis, warnings=tuple(warnings) + tuple(notes), routes=tuple(routes))


def _pair(up: FaceJob, other: FaceJob | None, stem: str, title: str, edges, flip_axis: str,
          warnings: tuple[str, ...] = (), profile: MachineProfile = DEFAULT_PROFILE) -> list[PartSide]:
    """Side 1 (``up`` placed with X along the long side) and, when ``other`` has work, side 2 turned over."""
    place = Placement.of(up, VENDOR)
    length, width = place.panel[2], place.panel[3]
    holes = []
    for bore in edges:
        x, y = place.point(bore.x, bore.y)
        holes.append(HHole(round(x, 3), round(y, 3), round(up.thickness - bore.below, 3), bore.diameter, bore.depth,
                           _direction(place.vector(bore.dx, bore.dy)), bore.name))
    first = _side(up, place.point, place.rect, (length, width), 1, f"{stem}__1", title, holes, flip_axis, warnings,
                  profile)
    if _ops(other) == 0:
        return [first]

    def turned(u: float, v: float) -> tuple[float, float]:
        x, y = place.point(up.width - u, v)          # the point under the top face, as the part lay for side 1
        return (x, width - y) if flip_axis == "x" else (length - x, y)

    def rect(x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
        (a, b), (c, d) = turned(x0, y0), turned(x1, y1)
        return min(a, c), min(b, d), max(a, c), max(b, d)
    second = _side(other, turned, rect, (length, width), 2, f"{stem}__2", title, (), flip_axis, profile=profile)
    return [replace(first, other_stem=second.stem), replace(second, other_stem=first.stem)]


def part_sides(entries: Iterable[Any], worktops: Iterable[FaceJob] = (),
               profile: MachineProfile = DEFAULT_PROFILE) -> list[PartSide]:
    """Every panel side with work, in the plan's order: cabinet panels (``DrilledCabinet``s), then worktops."""
    from mobilya.domain.drilling import face_view
    from mobilya.services.drilling_export import ascii_name
    from mobilya.services.horizontal_cnc import edge_bores, up_face
    sides: list[PartSide] = []
    for number, entry in enumerate(entries):
        parts = {p.role: p for p in entry.cabinet.parts()}
        for role in entry.plan.roles():
            part = parts[role]
            views = {view.face: view for view in entry.plan.face_views(role)}
            up = up_face(entry, part)
            opposite = up[0] + ("-" if up[1] == "+" else "+")
            part_id = entry.part_id(role)
            up_view = views.get(up) or face_view(entry.cabinet, part, up, [], [])
            up_job = view_job(up_view, part, "", part_id)
            other = view_job(views[opposite], part, "", part_id) if opposite in views else None
            found, skipped = edge_bores(entry, part, up, face_view(entry.cabinet, part, up, [], []))
            bores = [bore for bore in found if not bore.through]
            warnings = []
            if len(found) > len(bores):
                warnings.append(tr("{count} through holes in the edges left out: drill them by hand.",
                                   count=len(found) - len(bores)))
            if skipped:
                warnings.append(tr("{count} edge holes are not square to the edge; left out.", count=skipped))
            warnings += profile_warnings(up_job) + (profile_warnings(other) if other is not None else [])
            if not _ops(up_job) and not bores and not _ops(other):
                continue
            base = f"{ascii_name(entry.label)}__{ascii_name(part.display_name)}"
            stem = f"{part_id}__{base}" if part_id else base
            title = f"{part.display_name} · {entry.label}"
            sides += [replace(s, key=(number, role))
                      for s in _pair(up_job, other, stem, title, bores, profile.flip_axis, tuple(warnings), profile)]
    jobs: dict[str, dict[str, FaceJob]] = {}
    for job in worktops:
        jobs.setdefault(job.part_id or job.stem.rsplit("__", 1)[0], {})[
            "bottom" if job.stem.endswith("__bottom") else "top"] = job
    for key, pair in jobs.items():
        top, bottom = pair.get("top"), pair.get("bottom")
        up, other = (top, bottom) if _ops(top) or not _ops(bottom) else (bottom, top)
        if up is None or not (_ops(up) or _ops(other)):
            continue
        name = up.title.split(" — ")[0]
        base = ascii_name(name)
        stem = f"{up.part_id}__{base}" if up.part_id else base
        sides += [replace(s, key=("worktop", key)) for s in _pair(up, other, stem, name, (), profile.flip_axis)]
    return sides


# ------------------------------------------------------------------------------------------ writing
def _n(value: float) -> str:
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _ascii(text: str) -> str:
    from mobilya.services.gcode import ascii_comment
    return ascii_comment(text).replace('"', "'")


def _comment_lines(side: PartSide, profile: MachineProfile) -> list[str]:
    turn = {"x": "about the X axis: the front edge [Y0] goes to the back, the left stays on the left",
            "y": "about the Y axis: the left edge [X0] goes to the right, the front stays at the front"}[side.flip_axis]
    lines = [f"Freeniture {side.part_id} {side.title}".strip(),
             "EXPERIMENTAL: not yet tried on a Homag machine. Check it in woodWOP and dry-run it first.",
             f"Side {side.side}: {side.face} UP. X along the length, Y along the width, Z0 = underside.",
             f"Part {_n(side.length)} x {_n(side.width)} x {_n(side.thickness)} mm {side.material}"]
    if side.side == 1 and side.other_stem:
        lines.append(f"Then turn the part over {turn}: {side.other_stem}.mpr")
    if side.side == 2:
        lines.append(f"After {side.other_stem}.mpr the part was turned over {turn}. Never mirrored.")
    if side.jig:
        lines.append(f"{side.jig} pocket screw holes on this face: drilled with the jig, not here.")
    lines += [f"WARNING: {w}" for w in side.warnings]
    words = []
    for line in lines:          # KM rows of at most 80 characters
        text = _ascii(line)
        while len(text) > 78:
            cut = text.rfind(" ", 0, 78)
            cut = cut if cut > 20 else 78
            words.append(text[:cut])
            text = text[cut:].strip()
        words.append(text)
    return [f'KM="{w}"' for w in words]


def write_mpr(side: PartSide, profile: MachineProfile = DEFAULT_PROFILE) -> str:
    """The MPR text of one side (CR LF line ends, ASCII)."""
    tool = str(profile.mpr_tool)
    length, width, thickness = side.length, side.width, side.thickness
    lines = ["[H", 'VERSION="4.0 Alpha"', 'OP="0"', 'FM="1"', 'MAT="HOMAG"', 'INCH="0"', 'VIEW="NOMIRROR"',
             'ANZ="1"', f"_BSX={length:.6f}", f"_BSY={width:.6f}", f"_BSZ={thickness:.6f}", "_FNX=0.000000",
             "_FNY=0.000000", "_RNX=0.000000", "_RNY=0.000000", "_RNZ=0.000000", f"_RX={length:.6f}",
             f"_RY={width:.6f}", " ",
             "[001", f'L="{_n(length)}"', 'KM="Laenge in X"', f'B="{_n(width)}"', 'KM="Breite in Y"',
             f'D="{_n(thickness)}"', 'KM="Dicke in Z"', " "]
    cutouts = [r for r in side.rects if r.through]
    pockets = [r for r in side.rects if not r.through]
    last = {}                                           # contour number -> its last element
    for number, cut in enumerate(cutouts, 1):          # counter-clockwise, the tool left of it = inside
        contour = _cutout_contour(number, cut)
        last[number] = sum(1 for line in contour if line.startswith("$E")) - 1
        lines += contour
    for number, route in enumerate(side.routes, len(cutouts) + 1):
        lines += _route_contour(number, route)
    lines += ["<100 \\WerkStck\\", 'LA="L"', 'BR="B"', 'DI="D"', 'FNX="0"', 'FNY="0"', 'AX="0"', 'AY="0"', " "]
    lines += ["<101 \\Kommentar\\", *_comment_lines(side, profile), " "]
    for hole in sorted(side.vertical, key=lambda h: (-h.diameter, h.y, h.x)):
        lines += ["<102 \\BohrVert\\", f'XA="{_n(hole.x)}"', f'YA="{_n(hole.y)}"',
                  f'BM="{"LSL" if hole.through else "LS"}"', f'TI="{_n(hole.depth)}"', f'DU="{_n(hole.diameter)}"',
                  'AN="1"', 'MI="0"', 'S_="2"', 'AB="0"', 'WI="0"', 'KO="00"', " "]
    names = {"X+": "XP", "X-": "XM", "Y+": "YP", "Y-": "YM"}
    for hole in sorted(side.horizontal, key=lambda h: (h.direction, h.x, h.y)):
        lines += ["<103 \\BohrHoriz\\", f'XA="{_n(hole.x)}"', f'YA="{_n(hole.y)}"', f'ZA="{_n(hole.z)}"',
                  f'DU="{_n(hole.diameter)}"', f'TI="{_n(hole.depth)}"', f'BM="{names[hole.direction]}"', 'AN="1"',
                  'MI="0"', 'AB="0"', 'KO="00"', " "]
    for pocket in side.rounds:
        lines += _tasche(pocket.x, pocket.y, pocket.diameter, pocket.diameter, pocket.diameter / 2, pocket.depth, tool)
    for rect in pockets:
        x0, y0, x1, y1 = rect.x0, rect.y0, rect.x1, rect.y1
        x0, x1 = (x0 - EDGE_RUN if x0 <= 1e-6 else x0), (x1 + EDGE_RUN if x1 >= length - 1e-6 else x1)
        y0, y1 = (y0 - EDGE_RUN if y0 <= 1e-6 else y0), (y1 + EDGE_RUN if y1 >= width - 1e-6 else y1)
        lines += _tasche((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, 0.0, rect.depth, tool)
    for number, cut in enumerate(cutouts, 1):
        lines += ["<105 \\Konturfraesen\\", f'EA="{number}:0"', 'MDA="SEN"', 'RK="WRKL"', f'EE="{number}:{last[number]}"',
                  'MDE="SEN_AB"', 'EM="0"', 'RI="1"', f'TNO="{tool}"', 'SM="0"', 'S_="STANDARD"', 'F_="STANDARD"',
                  'AB="0"', f'ZA="{_n(-profile.overcut)}"', " "]
    first = len(cutouts) + 1
    for number, route in enumerate(side.routes, first):     # November 2026: the Formniture design, on the line
        z = -profile.overcut if route.through else thickness - route.depth
        lines += ["<105 \\Konturfraesen\\", f'EA="{number}:0"', 'MDA="SEN"', 'RK="NOWRK"',
                  f'EE="{number}:{len(route.points) - 1}"', 'MDE="SEN_AB"', 'EM="0"', 'RI="1"', f'TNO="{route.tool}"',
                  'SM="0"', 'S_="STANDARD"', 'F_="STANDARD"', 'AB="0"', f'ZA="{_n(z)}"', " "]
    lines.append("!")
    return CRLF.join(lines) + CRLF


def _cutout_contour(number: int, cut: VRect) -> list[str]:
    """A through cut-out as a counter-clockwise contour (the machine keeps the tool inside, RK=WRKL): a rectangle in
    four lines (KL); November 2026: a round one in two half circles (KA, DS=1), an elliptic one in lines along the
    ellipse never more than 0.02 mm off it (the format has no ellipse element)."""
    cx, cy, rx, ry = (cut.x0 + cut.x1) / 2, (cut.y0 + cut.y1) / 2, (cut.x1 - cut.x0) / 2, (cut.y1 - cut.y0) / 2
    if cut.shape == "round" or (cut.shape != "rect" and abs(rx - ry) < 1e-6):
        r = (rx + ry) / 2
        lines = [f"]{number}", "$E0", "KP", f"X={cx + r:.4f}", f"Y={cy:.4f}", "Z=0", "KO=00", " "]
        for index, x in enumerate((cx - r, cx + r), 1):
            lines += [f"$E{index}", "KA", f"X={x:.4f}", f"Y={cy:.4f}", f"I={cx:.4f}", f"J={cy:.4f}", f"R={r:.4f}",
                      "DS=1", " "]
        return lines
    if cut.shape != "rect":
        from mobilya.domain.cabinet import ellipse_points
        corners = ellipse_points(cx, cy, rx, ry, 0.0, 0.02)
        corners.append(corners[0])
    else:
        corners = [(cut.x0, cut.y0), (cut.x1, cut.y0), (cut.x1, cut.y1), (cut.x0, cut.y1), (cut.x0, cut.y0)]
    lines = [f"]{number}", "$E0", "KP", f"X={corners[0][0]:.4f}", f"Y={corners[0][1]:.4f}", "Z=0", "KO=00", " "]
    for index, (x, y) in enumerate(corners[1:], 1):
        lines += [f"$E{index}", "KL", f"X={x:.4f}", f"Y={y:.4f}", " "]
    return lines


def _route_contour(number: int, route: VRoute) -> list[str]:
    """A design pass as a contour: its start point, then lines (KL) and arcs (KA, ``DS`` by turn and size)."""
    import math
    from formniture.domain.paths import arc_of
    (x0, y0, _) = route.points[0]
    lines = [f"]{number}", "$E0", "KP", f"X={x0:.4f}", f"Y={y0:.4f}", "Z=0", "KO=00", " "]
    for index, ((ax, ay, bulge), (bx, by, _)) in enumerate(zip(route.points, route.points[1:]), 1):
        if abs(bulge) > 1e-9 and math.dist((ax, ay), (bx, by)) > 0.05:
            (cx, cy), radius, sweep = arc_of((ax, ay), (bx, by), bulge)
            turn = (1 if sweep > 0 else 0) + (2 if abs(sweep) > math.pi + 1e-9 else 0)
            lines += [f"$E{index}", "KA", f"X={bx:.4f}", f"Y={by:.4f}", f"I={cx:.4f}", f"J={cy:.4f}",
                      f"R={radius:.4f}", f"DS={turn}", " "]
        else:
            lines += [f"$E{index}", "KL", f"X={bx:.4f}", f"Y={by:.4f}", " "]
    return lines


def _tasche(x: float, y: float, length: float, width: float, radius: float, depth: float, tool: str) -> list[str]:
    return ["<112 \\Tasche\\", f'XA="{_n(x)}"', f'YA="{_n(y)}"', f'LA="{_n(length)}"', f'BR="{_n(width)}"',
            f'RD="{_n(radius)}"', 'WI="0"', f'TI="{_n(depth)}"', 'ZT="0"', 'XY="80"', 'DS="1"', f'T_="{tool}"',
            'F_="STANDARD"', 'KO="00"', " "]
