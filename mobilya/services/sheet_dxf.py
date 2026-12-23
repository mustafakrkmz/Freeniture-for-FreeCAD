"""One DXF drawing per sheet of the router plan (December 2026): every part in its place, for the workshop's own CAM.

The sheets are those of the sheet programs (``sheet_cnc.sheet_plan``: the parts far enough apart for the outline
cutter). A drawing holds the sheet's border (layer ``SHEET``), the closed outline every part is cut out along, at its saw
size and with its real shape, and what the face lying up needs: holes, grooves, pockets, cut-outs, edge profiles and a
Formniture design, on the layers of the per-face drawings. Each part's ID and name are on the layer ``LABEL``.
What the face lying up does not show (the other face, edge holes) is named in the README, part by part.
"""
from dataclasses import dataclass, replace
from typing import Any, Iterable

from mobilya.services.machining import FaceJob, MachineProfile
from mobilya.services.sheet_cnc import LeftOut, SheetJob, SheetPart, _Source, face_to_sheet

SHEET_LAYER = "SHEET"
LABEL_LAYER = "LABEL"


@dataclass(frozen=True)
class DrawnPart:
    part: SheetPart
    outline: tuple                         # ((x, y), …) on the sheet, closed, at the saw size
    designs: tuple = ()                    # the Formniture cuts of the face lying up, on the sheet
    profiles: tuple = ()                   # the edge profiles of the face lying up, on the sheet
    left_out: tuple[LeftOut, ...] = ()     # what this drawing does not show


def plain_faces(entries: Iterable[Any], boards: Iterable[FaceJob] = ()) -> dict[str, _Source]:
    """``{part ID: source}`` of a large face for the parts without holes or grooves on one: a board's own shape, a
    design or an edge profile still has to be drawn (``part_sources`` keeps only faces with operations)."""
    from mobilya.services.machining import view_job
    found: dict[str, _Source] = {}
    for entry in entries:
        parts = {p.role: p for p in entry.cabinet.parts()}
        for role in entry.plan.roles():
            part_id = entry.part_id(role)
            if not part_id or role not in parts:
                continue
            part = parts[role]
            large = [(view, view_job(view, part, "", part_id)) for view in entry.plan.face_views(role)]
            large = [(view, job) for view, job in large if job.main]
            if large:
                view, job = max(large, key=lambda item: (len(item[1].designs), len(item[1].profiles),
                                                         len(item[1].outline)))
                found[part_id] = _Source("", view.u_axis == part.plane_axes()[0][0], job, ())
    for job in boards:
        if job.part_id:
            found.setdefault(job.part_id, _Source("", True, job, ()))
    return found


def drawn_part(part: SheetPart, source: _Source | None, plain: _Source | None = None) -> DrawnPart:
    x0, y0, x1, y1 = part.rect
    rectangle = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    if source is not None and source.job is None and source.other is not None and source.other.outline:
        other = source.other               # work only underneath: the same outline seen from the face lying up
        outline = tuple((other.width - u, v) for u, v in reversed(other.outline))
        face = replace(source, job=FaceJob("", part.part_id, "", other.width, other.height, other.thickness,
                                           other.material, True, outline=outline,
                                           band=source.frame()[2]))
    elif source is not None and source.frame() is not None:
        face = source
    else:
        face = plain
    point = face_to_sheet(part, face) if face is not None else None
    if point is None or face.job is None:
        return DrawnPart(part, rectangle, left_out=part.left_out)
    job = face.job

    def inside(u: float, v: float) -> tuple[float, float]:     # a banded edge of the outline: its saw size
        x, y = point(u, v)
        return min(max(x, x0), x1), min(max(y, y0), y1)
    outline = tuple(inside(u, v) for u, v in job.outline) or rectangle
    designs = tuple(replace(cut, vertices=tuple((*point(u, v), bulge) for u, v, bulge in cut.vertices))
                    for cut in job.designs)
    profiles = []
    for item in job.profiles:
        (a, b), (c, d) = inside(item.x0, item.y0), inside(item.x1, item.y1)
        profiles.append(replace(item, x0=min(a, c), y0=min(b, d), x1=max(a, c), y1=max(b, d)))
    drawn = {"design": len(designs), "profile": len(profiles)}
    notes = []
    for note in part.left_out:
        if note.kind in drawn:
            if note.count > drawn[note.kind]:
                notes.append(replace(note, count=note.count - drawn[note.kind]))
        elif not (note.kind in ("shape", "mitre") and job.outline):
            notes.append(note)
    return DrawnPart(part, outline, designs, tuple(profiles), tuple(notes))


def drawn_parts(sheet: SheetJob, sources: dict[str, _Source], plain: dict[str, _Source]) -> list[DrawnPart]:
    return [drawn_part(part, sources.get(part.part_id), plain.get(part.part_id)) for part in sheet.parts]


def sheet_dxf(sheet: SheetJob, parts: list[DrawnPart], profile: MachineProfile) -> str:
    """DXF R12 text of one sheet, placed and named as the machine profile says (mm or inch)."""
    from mobilya.services.drilling_export import job_dxf
    job = replace(sheet.face_job(), designs=tuple(cut for p in parts for cut in p.designs),
                  profiles=tuple(item for p in parts for item in p.profiles))
    labels = [(p.part.rect, (p.part.part_id, p.part.name.split(" · ")[0])) for p in parts]
    return job_dxf(job, profile, [p.outline for p in parts], labels)


def drawing_lines(sheet: SheetJob, parts: list[DrawnPart]) -> list[str]:
    """Plain lines for the README: the sheet, its parts and what its drawing does not show."""
    lines = [f"{sheet.stem}.dxf  {sheet.material} {sheet.thickness:g} mm, {sheet.length:g} x {sheet.width:g}, "
             f"{len(parts)} parts"]
    for item in parts:
        lines.append(f"  {item.part.part_id}  {item.part.name}  {item.part.size_x:g} x {item.part.size_y:g}")
        lines += [f"      - {note.text()}" for note in item.left_out]
    return lines


__all__ = ["LABEL_LAYER", "SHEET_LAYER", "DrawnPart", "drawing_lines", "drawn_part", "drawn_parts", "plain_faces",
           "sheet_dxf"]
