"""Second-side (flip) programs (E++): the other large face of a part after its sheet program.

The sheet programs machine every part with its busiest large face up and cut it out. A part with
work on both large faces then gets a second program for the face that was underneath:

1. after the sheet program the operator turns the part over about the machine axis of the profile
   (``flip_axis``): about **X** the edge that lay at the front (low Y) goes to the back and left stays
   left; about **Y** the left edge goes to the right and the front stays at the front;
2. re-references it: pushes the part's corner named by the profile's origin (its saw edges, the
   band is not on yet) against the stops at X0 Y0, and sets Z0 on its new top face (or the table);
3. runs the program: the part keeps the orientation it had on the sheet (a part turned by 90° on
   the sheet stays turned), seen from above, so the face is seen from outside, as in the drilling
   plan: turned, never mirrored. Pocket screws on that face stay with the jig.

Coordinates: the face lying up now, (0,0) its lower-left saw corner as it lies, X along the
machine X. Opposite faces of a panel share their axes with the u axis mirrored (each is seen from
outside), so a point (u, v) of the second face lies under (W − u, v) of the first one; the sheet
places that point, and turning over about X maps (x, y) to (x, Sy − y), about Y to (Sx − x, y).
``validate_flip`` runs ``gcode.validate`` and checks that this chain keeps the turning sense (a
proper rotation of the face as seen from outside) and that every hole of the face is placed.
Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import dataclass, replace
from typing import Any, Iterable

from mobilya.i18n import tr
from mobilya.services.gcode import LINE_LIMIT, Check, GcodeError, Program, ascii_comment, generate, validate
from mobilya.services.machining import Area, FaceJob, MachineProfile, Placement, moved_area

EPS = 1e-6


def axis_text(axis: str) -> str:
    """How the part is turned over, in the interface language (sheet page, README)."""
    if axis == "y":
        return tr("about Y: the left edge goes to the right, the front stays at the front")
    return tr("about X: the front edge goes to the back, the left stays on the left")


def _axis_english(axis: str) -> str:
    if axis == "y":
        return "about the machine Y axis: the left edge goes to the right, the front stays at the front"
    return "about the machine X axis: the front edge [at Y0] goes to the back, the left stays on the left"


@dataclass(frozen=True)
class FlipJob:
    sheet_id: str
    part_id: str
    name: str                      # "Bottom · Kitchen 1"
    first_face: str                # the face machined on the sheet ("" when nothing was on top)
    face: str                      # the face lying up now
    axis: str                      # "x" | "y"
    job: FaceJob                   # the second side as it lies after turning (saw size, (0,0) its lower-left corner)
    left_out: int = 0              # pocket screws on that face (jig)
    mapping: tuple = ()            # ((u, v) of the face, (x, y) after turning) for three corners (for the checks)
    source_areas: tuple = ()       # the face's own areas, as planned (the checks follow them through ``mapping``)


def second_side(sheet: Any, part: Any, source: Any, axis: str, stem_of=None) -> FlipJob | None:
    """The second side of one part on a sheet, or None when the part has no work underneath."""
    from mobilya.services.sheet_cnc import _ops, face_to_sheet
    other = getattr(source, "other", None)
    if other is None or not _ops(other):
        return None
    point = face_to_sheet(part, source)
    if point is None:
        return None
    width = other.width
    sx, sy = part.size_x, part.size_y

    def turned(u: float, v: float) -> tuple[float, float]:
        x, y = point(width - u, v)          # under the first face, as the part lay on the sheet
        x, y = x - part.x, y - part.y
        return (round(x, 4), round(sy - y, 4)) if axis == "x" else (round(sx - x, 4), round(y, 4))
    bores = tuple(replace(b, x=turned(b.x, b.y)[0], y=turned(b.x, b.y)[1]) for b in other.bores if b.angled is None)
    areas = [moved for moved in (moved_area(area, turned, (0.0, 0.0, sx, sy)) for area in other.areas)
             if moved is not None]
    face = other.title.split(" — ")[-1]
    title = f"{part.name.split(' · ')[0]} — {face}"
    stem = stem_of(sheet, part) if stem_of else f"{sheet.sheet_id}__{part.part_id}__second_side"
    job = FaceJob(stem, part.part_id, title, sx, sy, sheet.thickness, sheet.material, True, bores, tuple(areas))
    left, bottom, right, top = other.band          # the saw corners of the face (the band is not on yet)
    corners = ((left, bottom), (other.width - right, bottom), (left, other.height - top))
    mapping = tuple((c, turned(*c)) for c in corners)
    return FlipJob(sheet.sheet_id, part.part_id, part.name, part.face, face, axis, job,
                   sum(1 for b in other.bores if b.angled is not None), mapping, tuple(other.areas))


def second_sides(sheets: Iterable[Any], sources: dict, profile: MachineProfile, stem_of=None) -> list[FlipJob]:
    """Every second side of the sheets (in sheet order, parts in cutting order)."""
    flips = []
    for sheet in sheets:
        for part in sheet.cut_order():
            flip = second_side(sheet, part, sources.get(part.part_id), profile.flip_axis, stem_of)
            if flip is not None:
                flips.append(flip)
    return flips


def flip_profile(profile: MachineProfile) -> MachineProfile:
    """The profile for a part already cut out: no outline, never turned again (it lies as it lay on the sheet)."""
    return replace(profile, contour=False, long_x=False)


def generate_flip(flip: FlipJob, profile: MachineProfile) -> Program:
    """The program of a second side: ``gcode.generate`` of the turned face with the turning in the header."""
    if not flip.job.bores and not flip.job.areas:
        raise GcodeError(tr("Nothing to machine on the second side of {part}.", part=flip.part_id))
    program = generate(flip.job, flip_profile(profile))
    lines = program.text.splitlines()
    lead = 2 if lines[0] == "%" else 0
    corner = {"bottom_left": "lower-left", "top_left": "upper-left", "bottom_right": "lower-right",
              "top_right": "upper-right"}[profile.origin]
    words = [f"SECOND SIDE of {flip.part_id} (sheet {flip.sheet_id}): after the sheet program turn the part over "
             f"{_axis_english(flip.axis)}.",
             f"Now {flip.face} is UP. Push the part's {corner} corner (saw edges) against the stops at X0 Y0 and set "
             f"Z0 on {'the table' if profile.z_zero == 'table' else 'its new top face'}.",
             "The holes land as in the drilling plan: the part is turned over, never mirrored."]
    if flip.left_out:
        words.append(f"{flip.left_out} pocket screw holes on this face are drilled with a jig, not here.")
    header = []
    for text in words:
        line = ""
        for word in ascii_comment(text).split():
            if len(line) + len(word) + 3 > LINE_LIMIT:
                header.append(f"({line})")
                line = word
            else:
                line = f"{line} {word}".strip()
        if line:
            header.append(f"({line})")
    text = "\n".join(lines[:lead + 1] + header + lines[lead + 1:]) + "\n"
    return Program(text, program.warnings, program.tools, program.loads, program.naive_loads)


def validate_flip(flip: FlipJob, profile: MachineProfile, text: str) -> Check:
    """``gcode.validate`` on the turned face, plus: the face keeps its turning sense (seen from outside, as in the
    drilling plan) and its corners land on the part as it lies."""
    check = validate(flip.job, flip_profile(profile), text)
    (a, pa), (b, pb), (c, pc) = flip.mapping
    face = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    placed = (pb[0] - pa[0]) * (pc[1] - pa[1]) - (pb[1] - pa[1]) * (pc[0] - pa[0])
    if face * placed <= 0:
        check.problems.append(tr("the second side of {part} would be mirrored", part=flip.part_id))
    for _, (x, y) in flip.mapping:
        if not (-0.05 <= x <= flip.job.width + 0.05 and -0.05 <= y <= flip.job.height + 0.05):
            check.problems.append(tr("the second side of {part} does not lie on the part", part=flip.part_id))
            break
    check.problems += _area_problems(flip)
    return check


def _area_problems(flip: FlipJob) -> list[str]:
    """F02: every planned area of the face, carried by the three corners of ``mapping`` alone (not by the writer),
    must be milled where its corners land: position and direction."""
    if not flip.source_areas:
        return []
    (a, pa), (b, pb), (c, pc) = flip.mapping
    du, dv = (b[0] - a[0], b[1] - a[1]), (c[0] - a[0], c[1] - a[1])
    det = du[0] * dv[1] - du[1] * dv[0]
    if abs(det) < EPS:
        return [tr("the second side of {part} does not lie on the part", part=flip.part_id)]
    ex, ey = (pb[0] - pa[0], pb[1] - pa[1]), (pc[0] - pa[0], pc[1] - pa[1])

    def carried(u: float, v: float) -> tuple[float, float]:
        s = ((u - a[0]) * dv[1] - (v - a[1]) * dv[0]) / det       # (u, v) = a + s·du + t·dv
        t = (du[0] * (v - a[1]) - du[1] * (u - a[0])) / det
        return pa[0] + s * ex[0] + t * ey[0], pa[1] + s * ex[1] + t * ey[1]
    width, height = flip.job.width, flip.job.height
    left = [sorted(area.corners()) for area in flip.job.areas]
    problems = []
    for area in flip.source_areas:
        points = [carried(u, v) for u, v in area.corners()]
        if not area.angle:          # an unturned one may be clipped to the part
            xs, ys = [p[0] for p in points], [p[1] for p in points]
            x0, y0, x1, y1 = max(min(xs), 0.0), max(min(ys), 0.0), min(max(xs), width), min(max(ys), height)
            if x1 - x0 <= EPS or y1 - y0 <= EPS:
                continue
            points = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        want = sorted(points)
        hit = next((i for i, got in enumerate(left)
                    if all(abs(p[0] - q[0]) <= 0.05 and abs(p[1] - q[1]) <= 0.05 for p, q in zip(want, got))), None)
        if hit is None:
            problems.append(tr("the second side of {part}: the {name} is not milled where the face has it (position "
                               "or direction)", part=flip.part_id, name=area.name or area.kind))
        else:
            left.pop(hit)
    return problems


def flip_lines(flips: Iterable[FlipJob], profile: MachineProfile) -> list[str]:
    """README lines: one per second-side program."""
    return [f"  {flip.job.stem}.nc  {flip.part_id}  {flip.name}: {flip.face}" for flip in flips]
