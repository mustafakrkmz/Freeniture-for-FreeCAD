"""Edge-hole programs (E+): dowel, minifix-bolt and confirmat holes in panel edges, on a 3-axis router.

A 3-axis router drills only from above, so the panel stands on edge in a vertical clamp
(Turkish: dik bağlama), the edge to drill on top. The fixture this module writes for:

- a straight fence along the machine X axis and an end stop at its left end, both square to the
  table; many routers have such a clamp at the front of the table, where the panel hangs down
  in front of the table so that a long panel fits under the gantry;
- the panel stands with the edge to drill on top, its face named in the header against the
  fence and its end named in the header against the stop;
- X0 = the stop, Y0 = the fence, Z0 = the top of the edge (touch off on the edge itself);
  X runs along the edge, Y across its thickness. The profile's ``edge_x``/``edge_y`` move the
  fixture away from the work zero when the clamp is fixed on the table.

Holes are drilled with the drill of their size (G81/G83 or written out for GRBL); a drill
without a peck setting pecks every 2 × its diameter here, because edge holes are deep. The
program is checked by the simulator like a face program, plus: every hole lies within the
edge's thickness and no hole goes deeper than the panel is wide. The DXF and holes.csv of the
edge stay as before; these programs are an option. Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import dataclass, replace
from typing import Any, Iterable

from mobilya.domain.drilling import SIDE_WORD, side_word
from mobilya.i18n import tr
from mobilya.services.gcode import LINE_LIMIT, Check, GcodeError, Program, ascii_comment, generate, validate
from mobilya.services.machining import FaceJob, MachineProfile, view_job

PECK_DIAMETERS = 2.0          # pecks of a drill without its own setting, in diameters


@dataclass(frozen=True)
class EdgeJob:
    job: FaceJob              # the edge as a face: width along the edge, height = panel thickness
    stop_end: str             # SIDE_WORD key of the end against the stop, e.g. "Y-"
    fence_face: str           # SIDE_WORD key of the face against the fence, e.g. "X-"
    depth_limit: float        # the panel's size along the hole direction

    def stop_text(self) -> str:
        return tr("{side} end", side=side_word(self.stop_end))

    def fence_text(self) -> str:
        return tr("{side} face", side=side_word(self.fence_face))


def edge_jobs(entries: Iterable[Any]) -> list[EdgeJob]:
    """Every drilled edge of the cabinets, with the file stem of its DXF (``face_file_name``)."""
    from mobilya.domain.drilling import AXIS_INDEX
    from mobilya.services.drilling_export import face_file_name
    jobs = []
    for entry in entries:
        parts = {p.role: p for p in entry.cabinet.parts()}
        for role in entry.plan.roles():
            part = parts[role]
            for view in entry.plan.face_views(role):
                if view.face[0] == part.thickness_axis:
                    continue
                stem = face_file_name(entry, part.display_name, view, "")
                job = view_job(view, part, stem, entry.part_id(role))
                if not job.bores:
                    continue
                depth = part.size[AXIS_INDEX[view.face[0]]]
                jobs.append(EdgeJob(replace(job, main=True, thickness=depth, fixture=True),
                                    f"{view.u_axis}{'+' if view.flip_u else '-'}", f"{view.v_axis}-", depth))
    return jobs


def fixture_profile(profile: MachineProfile) -> MachineProfile:
    """The profile as the fixture uses it: lower-left zero, Z0 on the edge, no outline, deep holes pecked."""
    tools = tuple(replace(t, stepdown=round(PECK_DIAMETERS * t.diameter, 3)) if t.kind == "drill" and not t.stepdown
                  else t for t in profile.tools)
    return replace(profile, origin="bottom_left", mirror=False, long_x=False, z_zero="top", contour=False,
                   tools=tools)


def generate_edge(edge: EdgeJob, profile: MachineProfile) -> Program:
    """The program of one edge (see the module docstring)."""
    job = edge.job
    fixture = fixture_profile(profile)
    warnings = []
    through = [b for b in job.bores if b.through]
    if through:
        warnings.append(tr("{count} through holes in the edge left out: drill them by hand.", count=len(through)))
        job = replace(job, bores=tuple(b for b in job.bores if not b.through))
    if not job.bores and not job.areas:
        raise GcodeError(tr("Nothing to drill on {face} with this fixture.", face=job.title))
    program = generate(job, fixture)
    body = program.text.splitlines()
    start = next(i for i, line in enumerate(body) if line in ("G21", "G20"))
    tools = [line for line in body[:start] if line.startswith("(T") and ": S" in line]
    header = body[:2] if body[0] == "%" else []        # E++ FANUC: the tape start and the program number first

    def comment(text: str) -> None:
        line = ""
        for word in ascii_comment(text).split():
            if len(line) + len(word) + 3 > LINE_LIMIT:
                header.append(f"({line})")
                line = word
            else:
                line = f"{line} {word}".strip()
        if line:
            header.append(f"({line})")

    deepest = max((b.depth for b in job.bores), default=0.0)
    comment(f"Freeniture edge program: {job.part_id} {job.title}".strip())
    comment("EDGE FIXTURE (vertical clamp): stand the panel on edge,")
    comment("THIS EDGE ON TOP, level with Z0.")
    comment(f"Edge {job.width:g} x {job.height:g} mm ({job.material}), holes up to {deepest:g} mm deep, "
            f"panel {edge.depth_limit:g} mm wide in that direction")
    comment(f"Against the end stop (X0): the {SIDE_WORD[edge.stop_end]} end of the part")
    comment(f"Against the fence (Y0): the {SIDE_WORD[edge.fence_face]} face of the part")
    offset = f" + fixture offset X{fixture.edge_x:g} Y{fixture.edge_y:g}" if fixture.edge_x or fixture.edge_y else ""
    comment(f"X along the edge from the stop, Y across the edge from the fence{offset}; Z0 = top of the edge, "
            f"safe Z {fixture.safe_z:g}; profile {profile.name}, {profile.dialect}, units {profile.units}")
    comment("!!! DRY-RUN THIS PROGRAM ON YOUR MACHINE FIRST: in the air or with Z raised. "
            "Check the clamp, the stop, the fence and Z0 before drilling. !!!")
    for warning in program.warnings + warnings:
        header.append(f"({ascii_comment('WARNING: ' + warning)[:LINE_LIMIT]})")
    text = "\n".join(header + tools + body[start:]) + "\n"
    return Program(text, program.warnings + warnings, program.tools, program.loads, program.naive_loads)


def validate_edge(edge: EdgeJob, profile: MachineProfile, text: str) -> Check:
    """``gcode.validate`` on the edge with the fixture profile, plus: holes inside the edge, depth inside the part."""
    fixture = fixture_profile(profile)
    check = validate(edge.job, fixture, text)
    for bore in edge.job.bores:
        if bore.through:
            continue
        if bore.y - bore.diameter / 2 < -1e-6 or bore.y + bore.diameter / 2 > edge.job.height + 1e-6:
            check.problems.append(tr("hole at X{x} breaks out of the {height} mm edge", x=f"{bore.x:g}",
                                     height=f"{edge.job.height:g}"))
        if bore.depth >= edge.depth_limit:
            check.problems.append(tr("hole at X{x} is deeper than the part", x=f"{bore.x:g}"))
    return check
