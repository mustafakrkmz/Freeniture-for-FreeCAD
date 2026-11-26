"""Check Freeniture's G-code independently with CAMotics (stage M).

    python tools/camotics_check.py [--camotics <folder>] [--out <folder>] [--quick] [--pictures]
                                   [--profiles grbl,linuxcnc,fanuc] [--resolution 1.0]

CAMotics (https://camotics.org, GPL, Cauldron Development) is a free CNC simulator with its own G-code
interpreter (LinuxCNC-like). This tool writes a sample project's programs — face, sheet, edge, horizontal
and second-side programs for the chosen controller profiles — next to a ``.camotics`` project each (the
tools of the machine profile, the panel or sheet as the workpiece) and then, for every program:

1. ``gcodetool --linearize`` (CAMotics' interpreter, canned cycles and arcs expanded): every WARNING or
   ERROR line is reported (the known "Tool Length Offset not supported" and "Auto-creating missing tool"
   notes are only counted), and its moves are compared with Freeniture's own simulator: the same drill
   bottoms, the same depth levels, the same feed path length, the same box per tool and the same tools;
2. ``camsim`` (CAMotics' cutting simulation, vertical tools only): the cut workpiece is read back as an
   STL and checked against the drilling plan, independently of Freeniture's simulator: at the centre of
   every hole, groove, pocket and cut-out the material starts at the planned depth (or there is none
   left for through work; a cut-out's drop stays in the simulation, so it is probed on the tool's path),
   beside every hole the panel top is untouched, the removed volume (an uncut workpiece simulated alike
   minus the cut one) matches the planned volume (overlaps counted once, the endmill's corner radius
   kept, within 3 % + half a grid cell on every wall of the work), and on sheets every part outline is
   cut through away from its tabs; after every M0 the first move is straight up (CAMotics warns that
   the position is unknown after a pause);
3. ``--pictures``: a shaded depth picture of every simulated workpiece (PNG, needs matplotlib).

Horizontal-unit programs drill sideways: CAMotics simulates only vertical tools, so they get step 1 only.
The simulation copy (``*.camotics.nc``, only written when it differs) changes two things CAMotics 1.2 cannot
run, nothing else: GRBL programs change tools with M0 and a ``(TOOL Tn …)`` comment that CAMotics cannot see,
so a ``Tn M6`` line is put after each such comment; and CAMotics 1.2 does not implement G83 (peck drilling;
it warns "Not implemented" and the cutting simulation comes out empty), so ``G83 … Q…`` becomes ``G81 …``:
the same hole without the pecks. Freeniture's own simulator then reads the same copy for the comparison; the
pecks themselves are checked by Freeniture's validators only.

The ``.camotics`` files open in the CAMotics window for a visual check (File ▸ Open Project). Exit code 0
when every program passes. Needs numpy for step 2 (FreeCAD's Python has it). No FreeCAD needed.
"""
import argparse
from dataclasses import dataclass, field, replace
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# CAMotics notes that are not problems of the program: it ignores tool length offsets (G43 H) and makes tools
# that the project lacks; after M0 (a pause, e.g. a tool change by hand) it does not know where the machine is
# (the program's own rule for that is checked by ``after_pauses``).
KNOWN_NOTES = ("Tool Length Offset not supported", "Auto-creating missing tool",
               "Position after synchronized command unknown in simulator")
INSTALL_DIRS = ("C:/Program Files/CAMotics", "C:/Program Files (x86)/CAMotics", "/usr/bin", "/usr/local/bin",
                "/Applications/CAMotics.app/Contents/MacOS")


# ------------------------------------------------------------------------------------------ CAMotics
def find_camotics(explicit: str | None = None) -> Path | None:
    """The folder with ``camsim`` and ``gcodetool``: the argument, ``MOBILYA_CAMOTICS``, PATH, the usual places."""
    names = ("camsim.exe", "camsim") if os.name == "nt" else ("camsim",)
    candidates = [explicit, os.environ.get("MOBILYA_CAMOTICS")]
    found = shutil.which("camsim")
    candidates += [str(Path(found).parent)] if found else []
    candidates += list(INSTALL_DIRS)
    for folder in candidates:
        if folder and any((Path(folder) / name).is_file() for name in names):
            return Path(folder)
    return None


def _exe(folder: Path, name: str) -> str:
    path = folder / (name + ".exe")
    return str(path if path.is_file() else folder / name)


def camotics_version(folder: Path) -> str:
    """CAMotics 1.2.0 prints 0.0 for ``--version``; the version is taken from its CHANGELOG when there is one."""
    log = folder / "CHANGELOG.md"
    if log.is_file():
        match = re.search(r"CAMotics\s+v?(\d+\.\d+\.\d+)", log.read_text(encoding="utf-8", errors="replace"))
        if match:
            return match.group(1)
    result = subprocess.run([_exe(folder, "camsim"), "--version"], capture_output=True, text=True, timeout=60)
    return (result.stdout or result.stderr).strip()


# ------------------------------------------------------------------------------------------ sample project
def sample_project():
    """Kitchen and wardrobe templates and a 5.2 m base run with a sink, a hob and a worktop joint (as the tests)."""
    from dataclasses import asdict
    from mobilya.domain.cabinet import Cabinet
    from mobilya.domain.layout import worktop_joints, worktop_pieces
    from mobilya.domain.presets import PRESETS
    from mobilya.services.drilling_export import DrilledCabinet, worktop_stem
    from mobilya.services.machining import worktop_jobs
    from mobilya.services.materials import load_catalog
    from mobilya.services.project import analyze
    base = dict(height=820, depth=560, plinth_height=100, worktop_thickness=38)
    run = [Cabinet(width=900, drawer_count=3, shelf_count=0, **base),
           Cabinet(width=1000, door_count=2, cutout="sink", **base), Cabinet(width=800, door_count=2, **base),
           Cabinet(width=900, door_count=2, **base),
           Cabinet(width=800, drawer_count=3, shelf_count=0, cutout="hob", cutout_width=560, cutout_depth=490, **base),
           Cabinet(width=800, door_count=1, **base)]
    presets = {p.key: p for p in PRESETS}
    specs = [(cabinet, x, 0.0, f"Alt {i + 1}") for i, (cabinet, x) in
             enumerate(zip(run, [sum(c.width for c in run[:i]) for i in range(len(run))]))]
    for i, key in enumerate(("kitchen_wall", "wardrobe", "corner_base", "shaker_base")):
        specs.append((presets[key].cabinet(connector="minifix" if i % 2 == 0 else "dowel"), 3000.0 * (i + 2), 3000.0,
                      f"K{i + 1}"))
    models = []
    for index, (cabinet, x, z, label) in enumerate(specs):
        models.append({"name": "Cabinet" if index == 0 else f"Cabinet{index:03d}", "label": label,
                       "parameters": asdict(cabinet), "placement": {"x": x, "y": 0.0, "z": z, "rotation": 0.0},
                       "part_count": len(cabinet.parts()),
                       "parts": [{"valid": True, "solid_count": 1, "thickness_axis": p.thickness_axis,
                                  "size_mm": list(p.size), "label": p.name, "role": p.role, "material": p.material}
                                 for p in cabinet.parts()]})
    catalog = load_catalog(ROOT / "mobilya/data/materials.json")
    analysis = analyze(models, catalog, None, "M1")
    entries = [DrilledCabinet.of(m["label"], Cabinet(**m["parameters"]), m["placement"]["z"], analysis.units[m["name"]])
               for m in models]
    pieces = worktop_pieces(analysis.models)
    worktops = worktop_jobs(pieces, worktop_joints(pieces), "M1", lambda p, side: worktop_stem(p, side, "M1"))
    return analysis, entries, catalog, worktops


# ------------------------------------------------------------------------------------------ cases
@dataclass
class Case:
    name: str
    family: str                  # face | sheet | edge | horizontal | flip
    profile_key: str
    text: str                    # the program as Freeniture writes it
    job: object                  # the FaceJob the program machines (machine placement by ``profile``)
    profile: object              # the profile as the program family uses it (fixture, flip, …)
    sheet: object = None         # SheetJob for sheet programs
    title: str = ""              # what the program is (the file names are short: Windows paths stay under 260)
    problems: list = field(default_factory=list)
    notes: dict = field(default_factory=dict)


def profiles(keys):
    from mobilya.services.machining import DEFAULT_PROFILE
    table = {"grbl": DEFAULT_PROFILE, "linuxcnc": replace(DEFAULT_PROFILE, dialect="linuxcnc"),
             "fanuc": replace(DEFAULT_PROFILE, dialect="fanuc")}
    return {key: table[key] for key in keys}


def _pick(jobs, quick: bool, count: int):
    """A spread of the jobs: the busiest ones and some in between (always the same ones)."""
    if not jobs:
        return []
    ranked = sorted(jobs, key=lambda j: (-(len(getattr(j, "bores", ())) + 3 * len(getattr(j, "areas", ()))), j.stem))
    count = min(len(ranked), max(1, count // 2) if quick else count)
    step = max(1, len(ranked) // count)
    return ranked[::step][:count]


def cases(profile_keys=("grbl", "linuxcnc"), quick: bool = False) -> list[Case]:
    from mobilya.services.drilling_export import cabinet_jobs
    from mobilya.services.edge_cnc import edge_jobs, fixture_profile, generate_edge
    from mobilya.services.flip_cnc import flip_profile, generate_flip, second_sides
    from mobilya.services.gcode import generate
    from mobilya.services.horizontal_cnc import generate_horizontal, horizontal_jobs
    from mobilya.services.sheet_cnc import generate_sheet, part_sources, sheet_plan
    analysis, entries, catalog, worktops = sample_project()
    face_jobs = [job for job in cabinet_jobs(entries) + list(worktops) if job.main]
    found: list[Case] = []
    for key, profile in profiles(profile_keys).items():
        chosen = _pick(face_jobs, quick, 6)
        chosen += [job for job in worktops if job.areas and job not in chosen][:1 if quick else 2]
        for job in chosen:
            found.append(Case(f"{key}__face__{job.stem}", "face", key, generate(job, profile).text, job, profile))
        sources = part_sources(entries, worktops)
        plan, _ = sheet_plan(analysis.rows, catalog, profile, sources, "M1")
        sheets = sorted(plan.sheets, key=lambda s: -sum(len(p.bores) + len(p.areas) for p in s.parts))
        for sheet in sheets[:1 if quick else 2]:
            found.append(Case(f"{key}__sheet__{sheet.stem}", "sheet", key, generate_sheet(sheet, profile).text,
                              sheet.face_job(), profile, sheet))
        edges = sorted(edge_jobs(entries), key=lambda e: (-len(e.job.bores), e.job.stem))
        for edge in edges[::max(1, len(edges) // (2 if quick else 4))][:2 if quick else 4]:
            found.append(Case(f"{key}__edge__{edge.job.stem}", "edge", key, generate_edge(edge, profile).text,
                              edge.job, fixture_profile(profile)))
        hjobs = horizontal_jobs(entries)
        for hjob in hjobs[:2 if quick else 4]:
            found.append(Case(f"{key}__horizontal__{hjob.job.stem}", "horizontal", key,
                              generate_horizontal(hjob, profile).text, hjob.job, profile))
        flat = [s for s in plan.sheets]
        flips = second_sides(flat, sources, profile)
        for flip in flips[:2 if quick else 4]:
            found.append(Case(f"{key}__flip__{flip.job.stem}", "flip", key, generate_flip(flip, profile).text,
                              flip.job, flip_profile(profile)))
    for number, case in enumerate(found, 1):
        case.title, case.name = case.name, f"{number:02d}_{case.profile_key}_{case.family}"
    return found


# ------------------------------------------------------------------------------------------ files
def simulation_copy(text: str) -> str:
    """GRBL changes tools at an M0 after a "(TOOL Tn …)" comment; CAMotics needs the T word to know the tool."""
    lines = []
    for line in text.splitlines():
        if line.startswith("G83 "):          # CAMotics 1.2: "Not implemented: G83 (Peck Drilling)"
            line = re.sub(r"\s*Q[-\d.]+", "", "G81 " + line[4:])
        lines.append(line)
        match = re.match(r"\(TOOL T(\d+)\b", line)
        if match and "M6" not in text and "M06" not in text:
            lines.append(f"T{match.group(1)} M6")
    return "\n".join(lines) + "\n"


def workpiece(case: Case) -> tuple[list[float], list[float]]:
    from mobilya.services.machining import Placement
    place = Placement.of(case.job, case.profile)
    x0, y0, x1, y1 = place.panel
    top = case.job.thickness if case.profile.z_zero == "table" else 0.0
    scale = 1 / 25.4 if case.profile.units == "inch" else 1.0
    return ([x0 * scale, y0 * scale, (top - case.job.thickness) * scale], [x1 * scale, y1 * scale, top * scale])


def write_case(case: Case, folder: Path, resolution: float) -> tuple[Path, Path]:
    """``<name>.nc`` (as Freeniture wrote it), the simulation copy when it differs, and ``<name>.camotics``."""
    folder.mkdir(parents=True, exist_ok=True)
    program = folder / f"{case.name}.nc"
    program.write_text(case.text, encoding="ascii", newline="\n")
    simulated = simulation_copy(case.text)
    run = program
    if simulated != case.text:
        run = folder / f"{case.name}.camotics.nc"
        run.write_text(simulated, encoding="ascii", newline="\n")
    tools = {}
    for tool in list(case.profile.tools) + list(case.profile.horizontal):
        tools[str(tool.number)] = {"number": tool.number, "units": "metric", "shape": "cylindrical",
                                   "length": max(60.0, getattr(tool, "reach", 0.0) + 20),
                                   "diameter": tool.diameter, "description": tool.label}
    low, high = workpiece(case)
    project = {"units": "imperial" if case.profile.units == "inch" else "metric", "resolution-mode": "manual",
               "resolution": resolution, "tools": tools,
               "workpiece": {"automatic": False, "margin": 0, "bounds": {"min": low, "max": high}},
               "files": [run.name]}
    target = folder / f"{case.name}.camotics"
    target.write_text(json.dumps(project, indent=1), encoding="utf-8")
    return run, target


# ------------------------------------------------------------------------------------------ step 1: gcodetool
def _messages(text: str) -> tuple[list[str], int]:
    problems, notes = [], 0
    for line in text.splitlines():
        if re.match(r"\s*(WARNING|ERROR|CRITICAL)", line):
            if any(note in line for note in KNOWN_NOTES):
                notes += 1
            else:
                problems.append(line.strip())
    return problems, notes


def linearized_moves(text: str, scale: float = 1.0) -> list[tuple[str, tuple, tuple, int]]:
    """(kind, start, end, tool) of the straight moves in gcodetool's output (G0 rapid, G1 feed), in mm."""
    position = [0.0, 0.0, 0.0]
    motion, tool, units = 0, 0, 1.0
    moves = []
    for raw in text.splitlines():
        if raw.startswith(("WARNING", "ERROR", "(")):
            continue
        line = re.sub(r"\(.*?\)", "", raw.upper())
        words = re.findall(r"([A-Z])\s*([-+]?\d*\.?\d+)", line)
        target = position[:]
        moved = False
        for letter, value in words:
            number = float(value)
            if letter == "G":
                if number in (0, 1):
                    motion = int(number)
                elif number == 20:
                    units = 25.4
                elif number == 21:
                    units = 1.0
            elif letter == "T":
                tool = int(number)
            elif letter in "XYZ":
                target["XYZ".index(letter)] = number * units
                moved = True
        if moved:
            moves.append(("rapid" if motion == 0 else "feed", tuple(position), tuple(target), tool))
            position = target
    return moves


def _summary(segments) -> dict:
    """What both interpreters must agree on: drill bottoms, depth levels, feed length, box and tools."""
    bottoms, levels, length, boxes, tools = [], set(), 0.0, {}, []
    for kind, start, end, tool in segments:
        if tool and (not tools or tools[-1] != tool):
            tools.append(tool)
        if kind == "rapid":
            continue
        length += math.dist(start, end)
        levels.add(round(end[2], 2))
        if abs(start[0] - end[0]) < 1e-6 and abs(start[1] - end[1]) < 1e-6 and end[2] < start[2] - 1e-6:
            bottoms.append((round(end[0], 2), round(end[1], 2), round(end[2], 2)))
        box = boxes.setdefault(tool, [math.inf, math.inf, math.inf, -math.inf, -math.inf, -math.inf])
        for point in (start, end):
            for i in range(3):
                box[i] = min(box[i], point[i])
                box[i + 3] = max(box[i + 3], point[i])
    return {"bottoms": sorted(bottoms), "levels": levels, "length": length, "boxes": boxes, "tools": tools}


def mobilya_segments(text: str) -> list[tuple[str, tuple, tuple, int]]:
    from mobilya.services.gcode import simulate
    segments = []
    for move in simulate(text):
        points = move.points(step=0.05) if move.kind == "arc" else [move.start, move.end]
        kind = "rapid" if move.kind == "rapid" else "feed"
        for a, b in zip(points, points[1:]):
            segments.append((kind, a, b, move.tool))
    return segments


def compare_paths(ours, theirs) -> list[str]:
    a, b = _summary(ours), _summary(theirs)
    problems = []
    if a["bottoms"] != b["bottoms"]:
        missing = sorted(set(a["bottoms"]) - set(b["bottoms"]))[:3]
        extra = sorted(set(b["bottoms"]) - set(a["bottoms"]))[:3]
        problems.append(f"drill bottoms differ ({len(a['bottoms'])} vs {len(b['bottoms'])}; only Freeniture {missing}, "
                        f"only CAMotics {extra})")
    if a["levels"] != b["levels"]:
        problems.append(f"depth levels differ: {sorted(a['levels'] ^ b['levels'])[:5]}")
    if abs(a["length"] - b["length"]) > max(0.5, 0.002 * a["length"]):
        problems.append(f"feed path length {a['length']:.1f} mm (Freeniture) vs {b['length']:.1f} mm (CAMotics)")
    if a["tools"] != b["tools"]:
        problems.append(f"tool order {a['tools']} vs {b['tools']}")
    for tool, box in a["boxes"].items():
        other = b["boxes"].get(tool)
        if other is None or any(abs(p - q) > 0.02 for p, q in zip(box, other)):
            problems.append(f"T{tool}: feed moves span {['%.2f' % v for v in box]} vs "
                            f"{['%.2f' % v for v in other] if other else None}")
    return problems


def run_gcodetool(folder: Path, program: Path) -> tuple[list[str], int, list]:
    result = subprocess.run([_exe(folder, "gcodetool"), "--linearize", program.name], capture_output=True, text=True,
                            cwd=program.parent, timeout=600)
    output = result.stdout + "\n" + result.stderr
    problems, notes = _messages(output)
    if result.returncode:
        problems.append(f"gcodetool exit code {result.returncode}")
    return problems, notes, linearized_moves(result.stdout)


# ------------------------------------------------------------------------------------------ step 2: camsim
def run_camsim(folder: Path, project: Path, stl: Path) -> tuple[list[str], int]:
    result = subprocess.run([_exe(folder, "camsim"), "--reduce=false", project.name, stl.name], capture_output=True,
                            text=True, cwd=project.parent, timeout=1800)
    problems, notes = _messages(result.stdout + "\n" + result.stderr)
    if result.returncode or not stl.is_file():
        problems.append(f"camsim exit code {result.returncode}")
    elif stl.stat().st_size <= 84:
        problems.append("camsim: empty simulation (no surface)")
    return problems, notes


class Mesh:
    """A CAMotics STL with a grid index for vertical rays."""

    def __init__(self, path: Path, cell: float = 4.0):
        import numpy as np
        self.np = np
        record = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        count = int(np.frombuffer(path.read_bytes()[80:84], dtype="<u4")[0])
        self.v = np.fromfile(path, dtype=record, count=count, offset=84)["v"]      # float32: big sheets fit
        self.cell = cell
        lo = self.v[:, :, :2].min(axis=1)
        hi = self.v[:, :, :2].max(axis=1)
        self.origin = lo.min(axis=0) - cell
        cx = np.floor((lo[:, 0] - self.origin[0]) / cell).astype(np.int64)
        cy = np.floor((lo[:, 1] - self.origin[1]) / cell).astype(np.int64)
        span = np.maximum(np.ceil((hi[:, 0] - lo[:, 0]) / cell), np.ceil((hi[:, 1] - lo[:, 1]) / cell))
        if span.max(initial=0) > 1:
            raise ValueError("triangles larger than the index cell")
        self.width = int(cx.max(initial=0)) + 3
        self.keys = cy * self.width + cx
        self.order = np.argsort(self.keys, kind="stable")
        self.sorted = self.keys[self.order]

    def volume(self) -> float:
        """The enclosed volume as the integral of z over the surface projected on XY (z is small, so a surface
        that is not perfectly closed far from the origin cannot spoil it the way the usual formula can)."""
        np = self.np
        total = 0.0
        for start in range(0, len(self.v), 1_000_000):
            v = self.v[start:start + 1_000_000].astype(np.float64)
            area = 0.5 * ((v[:, 1, 0] - v[:, 0, 0]) * (v[:, 2, 1] - v[:, 0, 1])
                          - (v[:, 2, 0] - v[:, 0, 0]) * (v[:, 1, 1] - v[:, 0, 1]))
            total += float((v[:, :, 2].mean(axis=1) * area).sum())
        return total

    def hits(self, x: float, y: float) -> list[float]:
        """Z of every crossing of the vertical line at (x, y), from the top down."""
        np = self.np
        cx = int(math.floor((x - self.origin[0]) / self.cell))
        cy = int(math.floor((y - self.origin[1]) / self.cell))
        index = []
        for dy in (-1, 0):
            for dx in (-1, 0):
                key = (cy + dy) * self.width + cx + dx
                lo, hi = np.searchsorted(self.sorted, [key, key + 1])
                index.append(self.order[lo:hi])
        tri = (self.v[np.concatenate(index)] if index else self.v[:0]).astype(np.float64)
        if not len(tri):
            return []
        (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = (tri[:, k].T for k in range(3))
        d = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
        ok = np.abs(d) > 1e-12
        d = np.where(ok, d, 1.0)
        l1 = ((y2 - y3) * (x - x3) + (x3 - x2) * (y - y3)) / d
        l2 = ((y3 - y1) * (x - x3) + (x1 - x3) * (y - y3)) / d
        l3 = 1 - l1 - l2
        inside = ok & (l1 >= -1e-9) & (l2 >= -1e-9) & (l3 >= -1e-9)
        z = (l1 * z1 + l2 * z2 + l3 * z3)[inside]
        return sorted({round(float(v), 3) for v in z}, reverse=True)

    def heightmap(self, step: float):
        """Highest upward-facing surface per pixel (NaN where the ray finds no material)."""
        np = self.np
        v = self.v
        normal_z = (v[:, 1, 0] - v[:, 0, 0]) * (v[:, 2, 1] - v[:, 0, 1]) - (v[:, 2, 0] - v[:, 0, 0]) * (v[:, 1, 1] - v[:, 0, 1])
        centre = v[normal_z > 1e-9].mean(axis=1)
        lo = v[:, :, :2].reshape(-1, 2).min(axis=0)
        hi = v[:, :, :2].reshape(-1, 2).max(axis=0)
        nx = int(math.ceil((hi[0] - lo[0]) / step)) + 1
        ny = int(math.ceil((hi[1] - lo[1]) / step)) + 1
        grid = np.full(nx * ny, -np.inf)
        ix = np.clip(((centre[:, 0] - lo[0]) / step).astype(np.int64), 0, nx - 1)
        iy = np.clip(((centre[:, 1] - lo[1]) / step).astype(np.int64), 0, ny - 1)
        np.maximum.at(grid, iy * nx + ix, centre[:, 2])
        grid = grid.reshape(ny, nx)
        grid[np.isinf(grid)] = np.nan
        return grid, (float(lo[0]), float(hi[0]), float(lo[1]), float(hi[1]))


@dataclass(frozen=True)
class Feature:
    kind: str            # "hole" | "area" (pocket, groove) | "cut" (a through cut-out: only the tool's ring goes)
    x: float             # centre (hole) or lower-left corner (area, cut), machine mm
    y: float
    size: tuple          # (radius,) or (width, height)
    bottom: float | None  # machine Z where the material starts again; None = through
    corner: float = 0.0  # corner radius the endmill leaves (areas, cuts); 0 at a corner on the panel edge
    tool: float = 0.0    # the cut-out tool's radius
    edges: tuple = (False, False, False, False)   # sides on the panel edge (left, bottom, right, top)


def expected(case: Case) -> list[Feature]:
    """The planned work in machine coordinates, from the job (not from the program)."""
    from mobilya.services.gcode import _endmill_for
    from mobilya.services.machining import Placement
    job, profile = case.job, case.profile
    place = Placement.of(job, profile)
    top = job.thickness if profile.z_zero == "table" else 0.0
    features = []
    for bore in job.bores:
        if bore.angled is not None or (case.family == "edge" and bore.through):
            continue
        x, y = place.point(bore.x, bore.y)
        depth = job.thickness if bore.through else bore.depth
        features.append(Feature("hole", x, y, (bore.diameter / 2,), None if bore.through else top - depth))
        if bore.counter_diameter and bore.counter_depth:
            features.append(Feature("hole", x, y, (bore.counter_diameter / 2,), top - bore.counter_depth))
    panel = place.panel
    for area in job.areas:
        x0, y0, x1, y1 = place.rect(area.x0, area.y0, area.x1, area.y1)
        depth = job.thickness if area.through else area.depth
        tool = _endmill_for(profile, area.width)
        r = tool.diameter / 2 if tool else 0.0
        edges = tuple(abs(a - b) < 1e-6 for a, b in zip((x0, y0, x1, y1), panel))
        if area.kind == "cutout":
            features.append(Feature("cut", x0, y0, (x1 - x0, y1 - y0), None, r, r, edges))
        else:
            features.append(Feature("area", x0, y0, (x1 - x0, y1 - y0), None if area.through else top - depth,
                                    r, 0.0, edges))
    return features


def _rounded(xx, yy, x0, y0, x1, y1, r, edges):
    """Cells inside a rectangle whose corners off the panel edge are rounded by r (numpy masks)."""
    inside = (xx >= x0) & (xx <= x1) & (yy >= y0) & (yy <= y1)
    if r <= 0:
        return inside
    left, bottom, right, top = edges
    for cx, cy, sx, sy, open_ in ((x0 + r, y0 + r, -1, -1, left or bottom), (x1 - r, y0 + r, 1, -1, right or bottom),
                                  (x1 - r, y1 - r, 1, 1, right or top), (x0 + r, y1 - r, -1, 1, left or top)):
        if open_:
            continue
        corner = ((xx - cx) * sx > 0) & ((yy - cy) * sy > 0) & ((xx - cx) ** 2 + (yy - cy) ** 2 > r * r)
        inside &= ~corner
    return inside


def planned_volume(case: Case, features: list[Feature], cell: float) -> float:
    """The material the plan removes from the workpiece (overlaps counted once; a cut-out's drop stays in it)."""
    import numpy as np
    low, high = workpiece(case)
    top = high[2]
    xs = np.arange(low[0] + cell / 2, high[0], cell)
    ys = np.arange(low[1] + cell / 2, high[1], cell)
    xx, yy = np.meshgrid(xs, ys)
    depth = np.zeros_like(xx)
    thickness = case.job.thickness
    for f in features:
        cut = thickness if f.bottom is None else top - f.bottom
        if f.kind == "hole":
            mask = (xx - f.x) ** 2 + (yy - f.y) ** 2 <= f.size[0] ** 2
        elif f.kind == "area":
            mask = _rounded(xx, yy, f.x, f.y, f.x + f.size[0], f.y + f.size[1], f.corner, f.edges)
        else:            # the ring the tool runs inside the outline: rounded outer corners, the drop inside stays
            r = f.tool
            mask = _rounded(xx, yy, f.x, f.y, f.x + f.size[0], f.y + f.size[1], r, (False,) * 4)
            mask &= ~((xx > f.x + 2 * r) & (xx < f.x + f.size[0] - 2 * r) & (yy > f.y + 2 * r) & (yy < f.y + f.size[1] - 2 * r))
        depth = np.where(mask, np.maximum(depth, cut), depth)
    return float(depth.sum() * cell * cell)


def _inside(feature: Feature, x: float, y: float, grow: float) -> bool:
    if feature.kind == "hole":
        return math.dist((x, y), (feature.x, feature.y)) <= feature.size[0] + grow
    return feature.x - grow <= x <= feature.x + feature.size[0] + grow and \
        feature.y - grow <= y <= feature.y + feature.size[1] + grow


def probe(case: Case, mesh: Mesh, features: list[Feature], resolution: float) -> tuple[list[str], int]:
    """Material at the planned depth inside every feature (a cut-out: through on the tool's path), untouched panel
    top just beside every hole."""
    problems, probes = [], 0
    top = case.job.thickness if case.profile.z_zero == "table" else 0.0
    bottom = top - case.job.thickness
    tolerance = 0.25 + 0.1 * resolution
    for feature in features:
        if feature.kind == "hole":
            points = [(feature.x, feature.y)]
            if feature.bottom is not None and feature.size[0] > 6:      # a counterbore ring / large cup
                points.append((feature.x + feature.size[0] * 0.6, feature.y))
        elif feature.kind == "cut":
            (w, h), r = feature.size, feature.tool
            points = [(feature.x + w / 2, feature.y + r), (feature.x + w / 2, feature.y + h - r),
                      (feature.x + r, feature.y + h / 2), (feature.x + w - r, feature.y + h / 2)]
        else:
            w, h = feature.size
            points = [(feature.x + w / 2, feature.y + h / 2)]
        for x, y in points:
            if any(other is not feature and other.kind == "hole" and feature.bottom is not None
                   and (other.bottom is None or other.bottom < feature.bottom - 0.01)
                   and _inside(other, x, y, resolution) for other in features):
                continue          # a deeper (or through) hole inside this one: a countersink's hole
            hits = mesh.hits(x, y)
            probes += 1
            first = hits[0] if hits else None
            if feature.bottom is None:
                if first is not None and first > bottom + tolerance:
                    problems.append(f"through work at X{x:.2f} Y{y:.2f}: material at Z{first:.3f}")
            elif first is None or abs(first - feature.bottom) > tolerance:
                problems.append(f"{feature.kind} at X{x:.2f} Y{y:.2f}: material starts at Z{first} instead of "
                                f"Z{feature.bottom:.3f}")
        if feature.kind == "hole":
            r = feature.size[0] + max(1.5, 1.5 * resolution)
            low, high = workpiece(case)
            for angle in (0.0, math.pi / 2, math.pi, 1.5 * math.pi):
                x, y = feature.x + r * math.cos(angle), feature.y + r * math.sin(angle)
                if not (low[0] + resolution < x < high[0] - resolution and low[1] + resolution < y < high[1] - resolution):
                    continue
                if any(_inside(other, x, y, resolution) for other in features):
                    continue
                if case.family == "sheet" and not _on_part(case, x, y, 2 * resolution):
                    continue
                hits = mesh.hits(x, y)
                probes += 1
                if not hits or abs(hits[0] - top) > tolerance:
                    problems.append(f"beside the hole at X{feature.x:.2f} Y{feature.y:.2f}: the top is at "
                                    f"Z{hits[0] if hits else None} instead of Z{top:g}")
                break
    return problems, probes


def after_pauses(text: str, profile) -> list[str]:
    """Freeniture's own rule, checked here because CAMotics says so: after an M0 (tool change by hand) the position is
    unknown, so the first move must be straight up to the safe height before any move in X or Y."""
    problems = []
    lines = [re.sub(r"\(.*?\)", "", line).strip() for line in text.splitlines()]
    for index, line in enumerate(lines):
        if not re.search(r"\bM0?0\b", line):
            continue
        for later in lines[index + 1:]:
            if re.search(r"\b[XYZ]-?[\d.]", later):
                if re.search(r"[XY]-?[\d.]", later) or not re.match(r"G0 Z", later):
                    problems.append(f"after the M0 in line {index + 1} the first move is {later!r}, not straight up")
                break
    return problems


def _on_part(case: Case, x: float, y: float, margin: float) -> bool:
    from mobilya.services.machining import Placement
    place = Placement.of(case.job, case.profile)
    for part in case.sheet.parts:
        x0, y0, x1, y1 = place.rect(*part.rect)
        if x0 + margin < x < x1 - margin and y0 + margin < y < y1 - margin:
            return True
    return False


def outlines(case: Case, mesh: Mesh, resolution: float) -> tuple[list[str], int]:
    """Sheets: a quarter along every side of every part, on the tool's path, nothing is left (no tab there)."""
    from mobilya.services.machining import Placement
    from mobilya.services.sheet_cnc import contour_tool
    place = Placement.of(case.job, case.profile)
    tool = contour_tool(case.profile)
    r = tool.diameter / 2
    top = case.job.thickness if case.profile.z_zero == "table" else 0.0
    bottom = top - case.job.thickness
    problems, probes = [], 0
    for part in case.sheet.parts:
        x0, y0, x1, y1 = place.rect(*part.rect)
        for x, y in ((x0 + (x1 - x0) / 4, y0 - r), (x0 + (x1 - x0) / 4, y1 + r), (x0 - r, y0 + (y1 - y0) / 4),
                     (x1 + r, y0 + (y1 - y0) / 4)):
            hits = mesh.hits(x, y)
            probes += 1
            if hits and hits[0] > bottom + 0.25 + 0.1 * resolution:
                problems.append(f"{part.part_id}: not cut through at X{x:.2f} Y{y:.2f} (material at Z{hits[0]})")
    return problems, probes


def picture(mesh: Mesh, target: Path, title: str, resolution: float) -> None:
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.colors import LightSource
    grid, extent = mesh.heightmap(max(resolution, 0.5))
    np = mesh.np
    filled = np.where(np.isnan(grid), np.nanmin(grid) - 2, grid)
    shade = LightSource(azdeg=315, altdeg=45).shade(filled, cmap=plt.get_cmap("copper"), vert_exag=4, blend_mode="soft")
    shade[np.isnan(grid)] = (1, 1, 1, 1)
    width = 10.0
    height = max(3.0, min(14.0, width * (extent[3] - extent[2]) / max(1.0, extent[1] - extent[0]))) + 0.6
    figure = plt.figure(figsize=(width, height), dpi=110)
    axes = figure.add_subplot(1, 1, 1)
    axes.imshow(shade, origin="lower", extent=extent, interpolation="nearest")
    axes.set_title(title, fontsize=9)
    axes.set_xlabel("X mm")
    axes.set_ylabel("Y mm")
    figure.tight_layout()
    figure.savefig(target)
    plt.close(figure)


# ------------------------------------------------------------------------------------------ run
def grid(case: Case, resolution: float) -> float:
    """CAMotics' grid: the asked resolution, coarser for big workpieces (about 25 million cells at most)."""
    low, high = workpiece(case)
    volume = math.prod(max(1.0, h - l) for l, h in zip(low, high))
    return max(resolution, math.ceil((volume / 25e6) ** (1 / 3) * 4) / 4)


def check(case: Case, folder: Path, camotics: Path, resolution: float, pictures: bool) -> Case:
    resolution = grid(case, resolution)
    case.notes["grid"] = resolution
    program, project = write_case(case, folder, resolution)
    problems, notes, theirs = run_gcodetool(camotics, program)
    case.notes["known_notes"] = notes
    scale = 25.4 if case.profile.units == "inch" else 1.0
    ours = mobilya_segments(simulation_copy(case.text))
    if scale != 1.0:
        theirs = [(k, tuple(v * scale for v in s), tuple(v * scale for v in e), t) for k, s, e, t in theirs]
    case.problems += problems + compare_paths(ours, theirs) + after_pauses(case.text, case.profile)
    if case.family == "horizontal":
        case.notes["simulated"] = "gcodetool only (CAMotics cuts with vertical tools)"
        return case
    try:
        import numpy  # noqa: F401
    except ImportError:
        case.notes["simulated"] = "no numpy: camsim not checked"
        return case
    stl = folder / f"{case.name}.stl"
    problems, _ = run_camsim(camotics, project, stl)
    case.problems += problems
    if problems:
        stl.unlink(missing_ok=True)
        return case
    mesh = Mesh(stl)
    features = expected(case)
    found, probes = probe(case, mesh, features, resolution)
    case.problems += found
    if case.family == "sheet":
        found, more = outlines(case, mesh, resolution)
        case.problems += found
        probes += more
    else:
        # the uncut workpiece as CAMotics meshes it, for the removed volume
        empty = folder / f"{case.name}_0.nc"
        empty.write_text("G21\nG90\nG0 Z5\nM30\n", encoding="ascii", newline="\n")
        blank = json.loads(project.read_text(encoding="utf-8"))
        blank["files"] = [empty.name]
        blank_project = folder / f"{case.name}_0.camotics"
        blank_project.write_text(json.dumps(blank, indent=1), encoding="utf-8")
        blank_stl = folder / f"{case.name}_0.stl"
        trouble, _ = run_camsim(camotics, blank_project, blank_stl)
        if not trouble:
            removed = Mesh(blank_stl).volume() - mesh.volume()
            planned = planned_volume(case, features, 0.25 if case.job.width * case.job.height < 2e6 else 0.5)
            case.notes["volume"] = (round(planned), round(removed))
            # the grid moves every wall by up to half a cell: allow that on the walls of the planned work
            top = case.job.thickness if case.profile.z_zero == "table" else 0.0
            walls = sum((2 * math.pi * f.size[0] if f.kind == "hole" else 2 * sum(f.size) * (2 if f.kind == "cut" else 1))
                        * (case.job.thickness if f.bottom is None else top - f.bottom) for f in features)
            slack = 0.03 * planned + 0.5 * resolution * walls + 50
            if abs(removed - planned) > slack:
                case.problems.append(f"removed volume {removed:.0f} mm3, planned {planned:.0f} mm3")
        blank_stl.unlink(missing_ok=True)
    case.notes["probes"] = probes
    if pictures:
        picture(mesh, folder / f"{case.name}.png", f"CAMotics: {case.name}", resolution)
    stl.unlink()
    return case


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--camotics", help="folder with camsim and gcodetool (default: MOBILYA_CAMOTICS, PATH, usual places)")
    parser.add_argument("--out", help="folder for the programs, projects, pictures and report (default: a temporary one)")
    parser.add_argument("--profiles", default="grbl,linuxcnc")
    parser.add_argument("--resolution", type=float, default=1.0, help="CAMotics grid in mm (default 1)")
    parser.add_argument("--quick", action="store_true", help="fewer programs per family")
    parser.add_argument("--pictures", action="store_true")
    parser.add_argument("--only", default="", help="families to check, e.g. face,sheet")
    args = parser.parse_args(argv)
    from mobilya import i18n
    i18n.set_language("en")
    camotics = find_camotics(args.camotics)
    if camotics is None:
        print("CAMotics was not found: install it (https://camotics.org) or pass --camotics <folder>.")
        return 2
    out = Path(args.out) if args.out else Path(tempfile.mkdtemp(prefix="mobilya_camotics_"))
    out.mkdir(parents=True, exist_ok=True)
    print(f"CAMotics {camotics_version(camotics)} in {camotics}; files in {out}")
    families = {f for f in args.only.split(",") if f}
    failed = 0
    report = []
    for case in cases(tuple(args.profiles.split(",")), args.quick):
        if families and case.family not in families:
            continue
        check(case, out, camotics, args.resolution, args.pictures)
        status = "ok" if not case.problems else "FAIL"
        failed += bool(case.problems)
        extra = ", ".join(f"{k} {v}" for k, v in case.notes.items())
        print(f"{status:4} {case.name} {case.title}  ({extra})", flush=True)
        for problem in case.problems[:6]:
            print(f"       - {problem}", flush=True)
        report.append({"name": case.name, "title": case.title, "family": case.family, "profile": case.profile_key,
                       "problems": case.problems, "notes": {k: str(v) for k, v in case.notes.items()}})
    (out / "camotics_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"{len(report)} programs, {failed} with problems.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
