"""Project-level analysis over every cabinet inspected from the native model."""
from dataclasses import dataclass, field
from typing import Any, Iterable

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.checks import DesignWarning, check
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.hardware import HardwareItem, drilling_notes, hanging_note, hardware, wall_hangers
from mobilya.domain.cabinet import cutout_kind_name
from mobilya.domain.layout import (
    WorktopPiece, continue_run, in_band, left_corner_in_band, plan_rectangles, spec_of, worktop_ends, worktop_issues,
    worktop_joints, worktop_pieces,
)
from mobilya.domain.kitchen import row_of
from mobilya.i18n import tr
from mobilya.services.costing import CostEstimate, estimate, merge_hardware
from mobilya.domain.production import DEFAULT_PROJECT_CODE
from mobilya.services.cutlist import CutlistRow, band_totals, from_model, group_rows, unit_ids, worktop_rows
from mobilya.services.materials import Catalog
from mobilya.services.nesting import NestingResult, nest

__all__ = ["ProjectAnalysis", "analyze", "footprint", "left_corner_in_band", "next_position", "spec_of",
           "turns_corner"]


@dataclass
class ProjectAnalysis:
    models: list[dict[str, Any]]
    rows: list[CutlistRow]
    grouped: list[CutlistRow]
    hardware: list[HardwareItem]
    drilling: list[str]
    nesting: NestingResult
    cost: CostEstimate
    warnings: list[tuple[str, DesignWarning]] = field(default_factory=list)
    project_code: str = DEFAULT_PROJECT_CODE
    units: dict[str, str] = field(default_factory=dict)     # cabinet name -> "M1-D3"
    bound: list[dict[str, Any]] = field(default_factory=list)   # stage BP1: the inspected bound parts

    @property
    def band_totals(self) -> dict[float, float]:
        return band_totals(self.rows)

    @property
    def part_count(self) -> int:
        return sum(row.quantity for row in self.rows)

    @property
    def panel_area_m2(self) -> float:
        return sum(row.area_m2 for row in self.rows)


def analyze(models: Iterable[dict[str, Any]], catalog: Catalog,
            worktops: list[dict[str, Any]] | None = None,
            project_code: str = DEFAULT_PROJECT_CODE, bound: Iterable[dict[str, Any]] | None = None) -> ProjectAnalysis:
    """Cut list, sheets, hardware and cost of the project.

    `worktops` are the worktop boards as read from the FreeCAD model; without them (a project not
    yet in FreeCAD, tests) they are computed from the placed cabinets. Every cut-list row carries its
    production ID (``<project_code>-D<n>-<part>``, see domain.production). Stage BP1: `bound` are the
    inspected bound parts; their boards join the cut list (``<project_code>-B<n>-<copy>``), sheets and cost.
    """
    models = list(models)
    units = unit_ids(models, project_code)
    rows: list[CutlistRow] = []
    items: list[HardwareItem] = []
    notes: list[str] = []
    warnings: list[tuple[str, DesignWarning]] = []
    for model in models:
        spec = spec_of(model)
        label = model.get("label", model.get("name", ""))
        rows.extend(from_model(model, units.get(model.get("name", ""), "")))
        items.extend(hardware(spec))
        if row_of(model) == "wall":                 # December 2026: a wall unit's hangers (and its back's word)
            items.append(wall_hangers(spec))
            if hanging_note(spec):
                notes.append(f"{label}: {hanging_note(spec)}")
        # A part exception's door handle is checked where the cabinet hangs (the rule's height depends on it).
        elevation = float(model.get("placement", {}).get("z", 0.0)) if spec.overrides else 0.0
        plan = drilling_plan(spec, elevation) if spec.overrides else None
        notes.extend(f"{label}: {note}" for note in drilling_notes(spec, plan))
        warnings.extend((label, warning) for warning in check(spec, elevation))
    pieces = worktop_pieces(models)
    if worktops is None:
        worktops = [worktop_model(piece) for piece in pieces]
    rows.extend(worktop_rows(worktops, project_code))
    bound = [model for model in (bound or ()) if "error" not in model]
    if bound:
        from mobilya.services.bound import rows as bound_rows
        from mobilya.services.bound_joints import items as joint_items, notes as joint_notes
        rows.extend(bound_rows(bound, project_code))
        items.extend(joint_items(bound))            # stage BP3: cam locks, dowels, pins, wall fixings
        notes.extend(joint_notes(bound))
        from mobilya.services.bound import shape_notes
        notes.extend(shape_notes(bound, project_code))      # stage BP4: how the shaped boards are cut
    items.extend(worktop_hardware(pieces, models))
    notes.extend(worktop_notes(pieces, models))
    warnings.extend((label, DesignWarning(f"worktop_{code}", message)) for label, code, message in worktop_issues(pieces))
    nesting = nest(rows, catalog)
    merged = merge_hardware(items)
    return ProjectAnalysis(models, rows, group_rows(rows), merged, notes, nesting,
                           estimate(rows, nesting, merged, catalog), warnings, project_code, units, bound)


def worktop_model(piece: Any) -> dict[str, Any]:
    """A computed worktop piece shaped like the FreeCAD model's report of it."""
    return {"role": piece.role, "label": piece.label, "size_mm": list(piece.size),
            "position_mm": list(piece.position), "material": piece.material,
            "axis": "X" if piece.framed else piece.axis,      # K+: a framed board runs along its own X
            "cabinets": list(piece.cabinets), "valid": True, "solid_count": 1}


def worktop_hardware(pieces: list[WorktopPiece], models: Iterable[dict[str, Any]] = ()) -> list[HardwareItem]:
    """Joint bolts where worktop boards meet (corners and splits of long runs); K+: end strips on the visible ends."""
    models = list(models)
    items = []
    joints = worktop_joints(pieces)
    bolts = sum(joint.bolts for joint in joints)
    if bolts:
        items.append(HardwareItem("worktop_joint_bolt", tr("Worktop joint bolt"), bolts, tr("pcs"),
                                  tr("{joints} joints; 3 per full-depth joint, 2 on shorter ones",
                                     joints=len(joints))))
    ends = [e for piece in pieces for e in worktop_ends(piece, models, pieces)] if models else []
    visible = sum(1 for e in ends if e.kind in ("panel", "free"))
    if visible:
        items.append(HardwareItem("worktop_end_strip", tr("Worktop end strip"), visible, tr("pcs"),
                                  tr("for the visible ends of the worktops, ironed or glued on")))
    tall = sum(1 for e in ends if e.kind == "tall")
    if tall:
        items.append(HardwareItem("worktop_sealant", tr("Sanitary silicone"), tall, tr("pcs"),
                                  tr("for the worktop ends against tall units (one cartridge each)")))
    return items


def worktop_notes(pieces: list[WorktopPiece], models: Iterable[dict[str, Any]] = ()) -> list[str]:
    """What the workshop needs to cut and join the worktops."""
    models = list(models)
    notes = []
    joints = worktop_joints(pieces)
    for piece in pieces:
        start, _ = piece.along()
        bits = [tr("{piece}: {length} × {width} × {thickness} mm {material}", piece=piece.label,
                   length=f"{piece.length:g}", width=f"{piece.width:g}", thickness=f"{piece.thickness:g}",
                   material=piece.material)]
        bits += mitre_notes(piece)
        for cutout in piece.cutouts:
            if piece.framed:          # K+: positions in the board's own frame
                low, front = cutout.local[0], min(cutout.local[2], piece.width - cutout.local[3])
                width, depth = cutout.size
            else:
                low = cutout.x0 if piece.axis == "X" else cutout.y0
                front = min(cutout.y0 - piece.y0, piece.y1 - cutout.y1) if piece.axis == "X" else                     min(cutout.x0 - piece.x0, piece.x1 - cutout.x1)
                width, depth = cutout.size if piece.axis == "X" else cutout.size[::-1]
            bits.append(tr("{kind} cut-out {width}×{depth} mm, {start} mm from the start of the board and {front} mm "
                           "from its edge; seal the cut edges", kind=cutout_kind_name(cutout.kind, cutout.shape), width=f"{width:g}",
                           depth=f"{depth:g}", start=f"{round(low - start, 1):g}", front=f"{round(front, 1):g}"))
        own = [j for j in joints if piece.role in (j.first, j.second)]
        if own:
            bits.append(tr("bolted joints: {count} (bolt pockets routed from below with a jig)", count=len(own)))
        for end in (worktop_ends(piece, models, pieces) if models else []):
            bits.append(_end_note(end))
        notes.append("; ".join(bits) + ".")
    return notes


def _end_note(end: Any) -> str:
    if end.kind == "tall":
        if end.end == "start":
            return tr("the start stops at the tall unit '{unit}': cut it square, seal the cut edge and the joint "
                      "with silicone", unit=end.unit)
        return tr("the end stops at the tall unit '{unit}': cut it square, seal the cut edge and the joint with "
                  "silicone", unit=end.unit)
    if end.kind == "free":
        if end.end == "start":
            return tr("the start reaches past the cabinets and shows: finish it with an end strip")
        return tr("the end reaches past the cabinets and shows: finish it with an end strip")
    if end.end == "start":
        return tr("the start shows over the decor end panel of '{unit}': finish it with an end strip", unit=end.unit)
    return tr("the end shows over the decor end panel of '{unit}': finish it with an end strip", unit=end.unit)


def mitre_notes(piece: WorktopPiece) -> list[str]:
    """K+: how a mitred board is cut: from its rectangle, each mitre at its angle off square."""
    import math
    if not piece.framed or not piece.outline:
        return []
    length, width = piece.board
    notes = []
    points = list(piece.outline)
    for index, p in enumerate(points):
        q = points[(index + 1) % len(points)]
        if abs(p[1] - q[1]) < 0.01 or abs(p[0] - q[0]) < 0.01:
            continue                      # an edge of the rectangle
        off_square = abs(math.degrees(math.atan2(q[0] - p[0], q[1] - p[1])))
        off_square = min(off_square, 180 - off_square)
        values = dict(angle=f"{round(off_square, 1):g}", front=f"{round(_edge_length(points, 0.0, length), 1):g}",
                      back=f"{round(_edge_length(points, width, length), 1):g}", length=f"{length:g}",
                      width=f"{width:g}")
        if max(p[0], q[0]) < length / 2:
            notes.append(tr("mitre at the start: {angle}° off square, the front edge {front} mm and the back edge "
                            "{back} mm long (cut from the {length} × {width} mm rectangle; the DXF has the shape)",
                            **values))
        else:
            notes.append(tr("mitre at the end: {angle}° off square, the front edge {front} mm and the back edge "
                            "{back} mm long (cut from the {length} × {width} mm rectangle; the DXF has the shape)",
                            **values))
    return notes


def _edge_length(points: list[tuple[float, float]], y: float, length: float) -> float:
    """Length of the outline's edge along the line y (the front 0 or the back of the board)."""
    xs = [p[0] for p in points if abs(p[1] - y) < 0.01]
    return max(xs) - min(xs) if len(xs) >= 2 else 0.0


def footprint(model: dict[str, Any]) -> tuple[float, float, float, float]:
    """(x_min, x_max, z_min, z_max) in project coordinates: fronts and fillers included."""
    placement = model.get("placement", {})
    spec = spec_of(model)
    z = placement.get("z", 0.0)
    rects = plan_rectangles(model)
    if not rects:   # not at a right angle: the old estimate from the carcass width
        x = placement.get("x", 0.0)
        return x, x + spec.width, z, z + spec.height
    return min(r[0] for r in rects), max(r[1] for r in rects), z, z + spec.height


def turns_corner(models: Iterable[dict[str, Any]], spec: Cabinet, elevation: float = 0.0,
                 other_wall: bool = False) -> bool:
    """Whether a new cabinet in this height band goes along another wall (after a corner, or by choice)."""
    models = list(models)
    if other_wall and continue_run(models, spec, elevation, "left") is not None:
        return True
    return continue_run(models, spec, elevation) is not None


def back_corner(placement: dict[str, float], spec: Cabinet) -> tuple[float, float]:
    """November 2026: the carcass's back left corner in the project's plan, from the cabinet's placement (whose point
    is its front left corner: the cabinet's own origin). Cabinets whose back corners share a line stand back to back
    with the wall (a wall cabinet's back on the base cabinets'), whatever their depths."""
    import math
    angle = math.radians(float(placement.get("rotation", 0.0)))
    x, y = float(placement.get("x", 0.0)), float(placement.get("y", 0.0))
    return (round(x - spec.depth * math.sin(angle), 6) + 0.0, round(y + spec.depth * math.cos(angle), 6) + 0.0)


def from_back_corner(x: float, y: float, rotation: float, spec: Cabinet) -> tuple[float, float]:
    """The placement point (front left corner) of a cabinet whose back left corner is at (x, y)."""
    import math
    angle = math.radians(float(rotation))
    return (round(x + spec.depth * math.sin(angle), 6) + 0.0, round(y - spec.depth * math.cos(angle), 6) + 0.0)


def back_line(models: Iterable[dict[str, Any]]) -> float | None:
    """Where the backs of the cabinets standing straight (rotation 0) are: the line furthest back (the wall); None
    without any."""
    lines = []
    for model in models:
        placement = model.get("placement", {})
        if abs(float(placement.get("rotation", 0.0)) % 360) > 1e-6 or "parameters" not in model:
            continue
        try:
            lines.append(back_corner(placement, Cabinet.of(model["parameters"]))[1])
        except (TypeError, ValueError):
            continue
    return max(lines) if lines else None


def overlapping(models: Iterable[dict[str, Any]], spec: Cabinet, placement: dict[str, float]) -> list[str]:
    """The labels of the cabinets a cabinet at ``placement`` would stand inside of (more than TOUCH into it, in plan
    and in height)."""
    from mobilya.domain.layout import plan_rectangles
    mine = {"parameters": _fields(spec), "placement": placement}
    rects, z = plan_rectangles(mine), float(placement.get("z", 0.0))
    found = []
    for model in models:
        try:
            other = Cabinet.of(model["parameters"])
        except (KeyError, TypeError, ValueError):
            continue
        oz = float(model.get("placement", {}).get("z", 0.0))
        if min(z + spec.height, oz + other.height) - max(z, oz) <= TOUCH:
            continue
        if any(min(a[1], b[1]) - max(a[0], b[0]) > TOUCH and min(a[3], b[3]) - max(a[2], b[2]) > TOUCH
               for a in rects for b in plan_rectangles(model)):
            found.append(model.get("label") or model.get("name", ""))
    return found


def _fields(spec: Cabinet) -> dict[str, Any]:
    from dataclasses import asdict
    return asdict(spec)


def next_position(models: Iterable[dict[str, Any]], spec: Cabinet, elevation: float = 0.0,
                  other_wall: bool = False) -> dict[str, float]:
    """Place a new cabinet next to the cabinets sharing its height band (base/wall runs).

    After a corner unit with its corner on the right the run continues along the other wall, rotated;
    otherwise the new cabinet goes to the right of the run, its left filler included. `other_wall`
    places it on the other wall of a corner unit with its corner on the left (where the run starts).
    November 2026: its back on the line of the backs already there (``back_line``): a 320 mm deep wall cabinet's
    back on the 560 mm base cabinets' back, not its front on their fronts.
    """
    models = list(models)
    if other_wall:
        started = continue_run(models, spec, elevation, "left")
        if started is not None:
            return started
    turned = continue_run(models, spec, elevation)
    if turned is not None:
        return turned
    right = 0.0
    for model in models:
        if in_band(model, elevation, elevation + spec.height):
            right = max(right, footprint(model)[1])
    line = back_line(models)
    y = round(line - spec.depth, 6) + 0.0 if line is not None else 0.0
    return {"x": float(right + spec.outer_left), "y": y, "z": float(elevation), "rotation": 0.0}


TOUCH = 2.0          # mm: units this close to each other stand against each other in a run


def _along(model: dict[str, Any], spec: Cabinet) -> tuple[float, float, float, float, float]:
    """(rotation, start, end, back line, z) of a unit along its own direction, fillers included. November 2026: the
    back line, so units of different depths standing against one wall are one row."""
    import math
    placement = model.get("placement", {})
    x, y = float(placement.get("x", 0.0)), float(placement.get("y", 0.0))
    rotation = float(placement.get("rotation", 0.0)) % 360
    angle = math.radians(rotation)
    cos, sin = math.cos(angle), math.sin(angle)
    outline = spec.plan_outline()
    low = min(rect[0] for rect in outline)
    high = max(rect[1] for rect in outline)
    base = x * cos + y * sin
    return rotation, base + low, base + high, -x * sin + y * cos + spec.depth, float(placement.get("z", 0.0))


def run_followers(models: Iterable[dict[str, Any]], model: dict[str, Any], spec: Cabinet,
                  placement: dict[str, float]) -> tuple[float, list[tuple[dict[str, Any], dict[str, float]]]]:
    """When ``model`` becomes ``spec`` at ``placement``: how far its right end moves, and the new placement
    of every unit standing against it on its right in the same row (the whole touching chain).

    Nothing moves when the unit itself was moved, turned or put in another row: then the user is placing
    it by hand and decides where the others go.
    """
    _, delta, moved = room_in_run(models, model, spec, placement)
    return delta, moved


def room_in_run(models: Iterable[dict[str, Any]], model: dict[str, Any], spec: Cabinet, placement: dict[str, float]
              ) -> tuple[dict[str, float], float, list[tuple[dict[str, Any], dict[str, float]]]]:
    """``run_followers``, and room on the left (October 2026): a unit growing on its left (a top reaching past its
    side) against a unit standing there moves right by as much, and the units on its right with it. Returns (its
    placement, how far its right end moves, the units moved)."""
    import math
    old = Cabinet.of(model["parameters"])
    before = model.get("placement", {})
    if any(abs(float(before.get(k, 0.0)) - float(placement.get(k, 0.0))) > 1e-6 for k in ("x", "y", "z", "rotation")):
        return placement, 0.0, []
    rotation, old_start, old_end, line, z = _along(model, old)
    _, new_start, new_end, _, _ = _along(model, spec)
    # November 2026: a unit is in the row of the units its height range meets (a tall bookcase pushes the wall cabinet
    # beside it; a base cabinet the bookcase), not by a floor/wall split.
    heights = (z, z + max(old.height, spec.height))
    candidates = []
    for other in models:
        if other.get("name") == model.get("name") or "parameters" not in other:
            continue
        try:
            other_spec = Cabinet.of(other["parameters"])
        except (TypeError, ValueError):
            continue
        o_rotation, start, end, o_line, o_z = _along(other, other_spec)
        meets = min(heights[1], o_z + other_spec.height) - max(heights[0], o_z) > TOUCH
        if meets and abs((o_rotation - rotation + 180) % 360 - 180) < 0.5 and abs(o_line - line) <= TOUCH:
            candidates.append((start, end, other, (o_z, o_z + other_spec.height)))
    angle = math.radians(rotation)
    grow = old_start - new_start
    shift = grow if grow > 1e-6 and any(abs(end - old_start) <= TOUCH for _, end, _, _ in candidates) else 0.0
    if shift:                           # a unit against its left end: it moves right to make the room
        placement = dict(placement)
        placement["x"] = round(float(placement.get("x", 0.0)) + shift * math.cos(angle), 6)
        placement["y"] = round(float(placement.get("y", 0.0)) + shift * math.sin(angle), 6)
    delta = new_end + shift - old_end
    if abs(delta) < 1e-6:
        return placement, 0.0, []
    # The touching chain on its right: each next unit stands against the end of one already in it (and meets its
    # heights), so a wall cabinet beside a bookcase beside the unit moves too.
    followers = []
    chain = [(old_end, heights)]
    for start, end, other, other_z in sorted(candidates, key=lambda item: item[0]):
        if start < old_end - TOUCH:
            continue                      # on the left, or overlapping: not pushed
        if any(abs(start - reach) <= TOUCH and min(zs[1], other_z[1]) - max(zs[0], other_z[0]) > TOUCH
               for reach, zs in chain):
            followers.append(other)
            chain.append((end, other_z))
    moved = []
    for other in followers:
        p = dict(other.get("placement", {}))
        p["x"] = round(float(p.get("x", 0.0)) + delta * math.cos(angle), 6)
        p["y"] = round(float(p.get("y", 0.0)) + delta * math.sin(angle), 6)
        moved.append((other, p))
    return placement, delta, moved
