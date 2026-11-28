"""Drilling model, the whole plan of a cabinet: built from every topic, checked, cached, stored, and the questions
asked of it (hinge clashes, handles that do not fit, boards drilled from the other side)."""
from collections import Counter
from dataclasses import fields, replace
from functools import lru_cache
from typing import Any

from mobilya.i18n import language, tr
from ..cabinet import Cabinet
from ..cabinet import HINGE_END_RANGE
from .common import AXIS_INDEX, _blind, _Builder, connector_name, DrillingPlan, DrillIssue, EdgeProfile, Groove, Hole
from .leg_holes import _levellers
from .carcass_joints import _bend_seams, _carcass_joints, _edge_dowels, FACED_PURPOSES, flipped_roles, _frame_dowels
from .panel_screws import _back_grooves, _duct_holes, _end_panel_screws, _filler_screws
from .collisions import _check_collisions_and_bounds
from .sliding_doors import _sliding
from .shelf_holes import _shelf_pins
from .hinge_holes import _hinge_board_issues, HingeFix, _hinges
from .handle_holes import _handle_role, _handles, _latches, _top_rail_issues
from .drawer_holes import _drawers


def faced_roles(cabinet: Cabinet) -> set[str]:
    """The boards that take cam lock housings or pocket holes in a large face: those can be drilled from the other
    face. Dowels and confirmat go into edges and through the side from its outside; hinge cups, shelf pins and handle
    holes have one right face."""
    return {h.role for h in drilling_plan(cabinet).holes if h.purpose in FACED_PURPOSES}


def flip_problems(cabinet: Cabinet) -> dict[tuple[str, str], str]:
    """A board told to take its holes on the other face that has no cam lock housing or pocket hole now."""
    flipped = flipped_roles(cabinet)
    if not flipped:
        return {}
    faced = faced_roles(cabinet)
    return {(role, "flip_holes"): tr("Only cam lock housings (minifix) and pocket holes are drilled into a face; this "
                                     "part has none now (carcass joints: {joint}).",
                                     joint=connector_name(cabinet.connector, cabinet))
            for role in flipped - faced}


def hinge_shelf_clashes(cabinet: Cabinet, elevation: float = 0.0) -> list[DrillIssue]:
    """The hinges left at the height of a shelf or a fixed board on their upright (the engine moves a hinge off a
    board where it can; these are the ones it could not move): the board would have to be notched."""
    try:
        return [issue for issue in drilling_plan(cabinet, elevation).issues if issue.code == "hinge_board"]
    except ValueError:
        return []


def hinge_clash_fixes(cabinet: Cabinet, elevation: float = 0.0, most: int = 3) -> list[HingeFix]:
    """Changes that take every hinge off the shelves, the nearest first: the hinges' distance from the door ends, then
    the number of shelves (fewer first). Each one is checked by drilling the cabinet with it."""
    if not hinge_shelf_clashes(cabinet, elevation):
        return []

    def clear(**changes: Any) -> bool:
        try:
            changed = replace(cabinet, **changes)
        except ValueError:
            return False
        issues = drilling_plan(changed, elevation).issues
        return not any(issue.code in ("hinge_board", "door_hinges", "door_short") for issue in issues)

    low, high = HINGE_END_RANGE
    current = cabinet.hinge_end
    ends = sorted({float(v) for v in range(int(low), int(high) + 1, 10)} - {float(current)},
                  key=lambda v: (abs(v - current), v))
    fixes = [HingeFix("hinge_end", value, tr("Hinges {value} mm from the door ends", value=f"{value:g}"))
             for value in ends if clear(hinge_end=value)][:most]
    counts = list(range(cabinet.shelf_count - 1, -1, -1)) + list(range(cabinet.shelf_count + 1,
                                                                        cabinet.shelf_count + 4))
    shelves = []
    for count in counts:
        if len(shelves) >= most:
            break
        if clear(shelf_count=count):
            shelves.append(HingeFix("shelf_count", count, tr("{count} shelves", count=count)))
    return fixes + shelves


def handle_misfits(cabinet: Cabinet, before: Cabinet | None = None) -> list[str]:
    """November 2026: why a bar handle of the cabinet is longer than its door or drawer front allows (it would be left
    out), leaving out what ``before`` (the cabinet as it was) had already: a change brings no new one."""
    def found(item: Cabinet) -> list[str]:
        return [issue.message for issue in drilling_plan(item).issues if issue.code == "handle_fit"]
    known = set(found(before)) if before is not None else set()
    return [message for message in found(cabinet) if message not in known]


def handle_choice_misfits(cabinet: Cabinet, before: Cabinet | None = None) -> list[str]:
    """November 2026: the new misfits (``handle_misfits``) that the handle choice made: those the cabinet would not
    have with the handles it had before (a new one: the usual handles). A handle spacing longer than a door is refused;
    a door made narrower or split into a pair (the door map) keeps doing as before: its handle is left out, the
    drilling plan says why, and the change goes through."""
    new = handle_misfits(cabinet, before)
    if not new:
        return []
    reference = before if before is not None else Cabinet()
    names = [f.name for f in fields(Cabinet) if "handle" in f.name]
    try:
        own = tuple(o for o in cabinet.overrides if "handle" not in o.key)
        kept = tuple(o for o in reference.overrides if "handle" in o.key)
        with_old = replace(cabinet, **{name: getattr(reference, name) for name in names}, overrides=own + kept)
    except ValueError:
        return new                          # the old handles do not even go on it: the choice is the change
    geometry = set(issue.message for issue in drilling_plan(with_old).issues if issue.code == "handle_fit")
    old = {_handle_role(message) for message in geometry}
    return [message for message in new if _handle_role(message) not in old]


def drilling_plan(cabinet: Cabinet, elevation: float = 0.0, extra: tuple = ()) -> DrillingPlan:
    """Every hole of the cabinet; `elevation` (cabinet bottom above the floor) places handles.

    Stage BP3: ``extra`` are the holes and grooves the joints of bound parts make in the cabinet's boards (part-local,
    like its own). They are checked with the cabinet's own holes by the same rules (and checked first: an adjustment
    pin hole yields to them, a shelf pin moves a pitch); without them the plan is exactly the cabinet's own.

    Computed once per cabinet, elevation, extras and language; every caller gets its own lists."""
    plan = _cached_plan(cabinet, float(elevation), language(), tuple(extra))
    return DrillingPlan(plan.cabinet, list(plan.holes), list(plan.issues), Counter(plan.counts), list(plan.grooves),
                        plan.elevation, list(plan.profiles))


@lru_cache(maxsize=1024)
def _cached_plan(cabinet: Cabinet, elevation: float, _language: str, extra: tuple = ()) -> DrillingPlan:
    return _build_plan(cabinet, elevation, extra)


def raw_issues(cabinet: Cabinet, elevation: float = 0.0) -> tuple:
    """November 2026: the issues of the cabinet's own holes before the collision checks; the drilling plan's issues
    start with exactly these (``_build_plan``), so a change they already refuse needs no full plan."""
    return tuple(_raw_plan(cabinet, float(elevation), language()).issues)


@lru_cache(maxsize=512)
def _raw_plan(cabinet: Cabinet, elevation: float, _language: str) -> DrillingPlan:
    """The cabinet's own holes before the checks (shared by its plans with and without extras)."""
    builder = _Builder(cabinet, elevation)
    _carcass_joints(builder)
    _edge_dowels(builder)
    _bend_seams(builder)
    _frame_dowels(builder)
    _hinges(builder)
    _hinge_board_issues(builder)
    _top_rail_issues(builder)
    _shelf_pins(builder)
    _drawers(builder)
    _handles(builder)
    _sliding(builder)
    _interior(builder)
    _front_design_issues(builder)
    _latches(builder)
    _levellers(builder)
    _filler_screws(builder)
    _end_panel_screws(builder)
    _duct_holes(builder)
    _back_grooves(builder)
    _own_operations(builder)
    _formniture_designs(builder)
    _shape_issues(builder)
    return builder.plan


def _front_design_issues(b: _Builder) -> None:
    """A CNC design milled into chipboard frays at the edges of the cut: it is made in MDF (painted or foiled)."""
    cabinet = b.cabinet
    if cabinet.front_design != "none" and "mdf" not in cabinet.front_material.casefold():
        b.issue("cnc_material", tr("The CNC front design is milled into the fronts: it needs MDF (painted or foiled); "
                                   "in {material} the edges of the cut fray.", material=cabinet.front_material))


def _interior(b: _Builder) -> None:
    """The screw pilots and the warnings of the interior fittings (hanging rails, pull-outs, lift-up struts)."""
    cabinet = b.cabinet
    if not cabinet.gap_fittings and not any(leaf.hinge_side == "top" for leaf in cabinet.door_leaves()):
        return
    from ..interior import plan as interior_plan
    holes, issues = interior_plan(cabinet, b.parts)
    for role, face, point, purpose, diameter, depth, joint in holes:
        part = b.parts.get(role)
        if part is None:
            continue
        axis = AXIS_INDEX[face[0]]
        point = list(point)
        point[axis] = part.position[axis]           # the face's own coordinate is set by face_hole
        b.face_hole(part, face, point, purpose, diameter, _blind(depth, part.size[axis]), joint)
        b.plan.counts["fitting_screw"] += 1
    for code, message, role in issues:
        b.issue(code, message, role)


def _own_operations(b: _Builder) -> None:
    """The grooves, rabbets and holes the user put on single parts (``Cabinet.own_operations``); checked with the
    cabinet's own holes, so one that meets a connector is reported (and refused when it is set)."""
    for role, cuts in b.cabinet.own_operations().items():
        for number, cut in enumerate(cuts, 1):
            if cut.kind == "hole":
                b.plan.holes.append(Hole(role, "own_hole", cut.face, cut.origin, cut.direction, cut.diameter,
                                         cut.depth, cut.through, joint=f"{role}-op-{number}"))
            elif cut.edge:                  # a chamfer, roundover or cove (November 2026)
                b.plan.profiles.append(EdgeProfile(role, cut.face, cut.edge, cut.kind, cut.size, cut.low, cut.high))
            else:
                b.plan.grooves.append(Groove(role, cut.face, cut.low, cut.high, cut.kind))
            b.plan.counts["own_operation"] += 1


SHAPE_PLAY = 0.1                # mm: a hole may touch a board's own outline this much


def _shape_issues(b: _Builder) -> None:
    """November 2026: a hole a board's own shape (``board_shape``) would cut away, or one into an edge the shape has
    moved, is reported (and so the shape is refused when it is set): a hole in a face keeps its whole circle inside the
    outline, one into an edge starts on it and ends inside."""
    shaped = {part.role: part for part in b.parts.values() if part.shape}
    if not shaped:
        return
    from ..board_shape import edge_distance, inside, polygon, to_board
    outlines = {role: polygon(part.shape) for role, part in shaped.items()}
    for hole in b.plan.holes:
        part = shaped.get(hole.role)
        if part is None:
            continue
        points = outlines[hole.role]
        axis = "XYZ".index(part.thickness_axis)
        start = to_board(hole.origin, part.size, part.thickness_axis)
        if abs(hole.direction[axis]) > 0.999:           # into a large face: its circle stays on the board
            fits = inside(points, start) and edge_distance(points, start) >= hole.diameter / 2 - SHAPE_PLAY
        else:                                           # into an edge: from the outline into the board
            end = to_board(tuple(o + d * hole.depth for o, d in zip(hole.origin, hole.direction)), part.size,
                           part.thickness_axis)
            fits = edge_distance(points, start) <= 0.5 and inside(points, end)
        if not fits:
            b.issue("shape_hole", tr("{part}: its shape cuts away a hole ({hole}).", part=part.display_name,
                                     hole=hole.name), part.role)


def _formniture_designs(b: _Builder) -> None:
    """November 2026: a hole on a front with a Formniture design keeps MIN_WALL to the design's cuts (a hinge cup
    behind a deep pocket, a handle hole in a groove); a design in chipboard is reported like a CNC front design."""
    if not any(o.key == "design" for o in b.cabinet.overrides):
        return
    from ..formniture_link import hole_issues
    for code, message, role in hole_issues(b.cabinet, b.parts, b.plan.holes):
        b.issue(code, message, role)
    if b.cabinet.front_machining() and b.cabinet.front_design == "none" and \
            "mdf" not in b.cabinet.front_material.casefold():
        b.issue("design_material", tr("The CNC front design is milled into the fronts: it needs MDF (painted or "
                                      "foiled); in {material} the edges of the cut fray.",
                                      material=b.cabinet.front_material))


def _build_plan(cabinet: Cabinet, elevation: float, extra: tuple = ()) -> DrillingPlan:
    raw = _raw_plan(cabinet, elevation, language())
    builder = _Builder(cabinet, elevation)
    own, _ = _hole_changes(cabinet, raw.holes, builder.parts)
    builder.plan.holes = [item for item in extra if isinstance(item, Hole)] + own
    builder.plan.grooves = list(raw.grooves) + [item for item in extra if isinstance(item, Groove)]
    builder.plan.profiles = list(raw.profiles)
    builder.plan.issues = list(raw.issues)
    builder.plan.counts = Counter(raw.counts)
    _check_collisions_and_bounds(builder)
    return builder.plan


def _hole_changes(cabinet: Cabinet, holes: list, parts: dict) -> tuple[list, dict]:
    """November 2026: the rule's holes changed or left out on single parts (``domain.hole_changes``); and role -> the
    changes that no hole of the rules matches now."""
    if not cabinet.overrides:
        return list(holes), {}
    from ..hole_changes import apply, parse_changes
    table = {role: parse_changes(own["holes"]) for role, own in cabinet.overrides_by_role().items() if "holes" in own}
    return apply(holes, table, parts)


def unmatched_hole_changes(cabinet: Cabinet, elevation: float = 0.0) -> dict:
    """Role -> the hole changes that name a hole the rules no longer make (the cabinet changed since)."""
    if not cabinet.overrides or not any(o.key == "holes" for o in cabinet.overrides):
        return {}
    raw = _raw_plan(cabinet, float(elevation), language())
    return _hole_changes(cabinet, raw.holes, {p.role: p for p in cabinet.parts()})[1]


BLOCKING = ("collision", "meet", "outside", "groove_clash")     # issues that leave a hole that cannot be drilled


def checked_plan(owner: object, holes: list, grooves: list = ()) -> DrillingPlan:
    """Stage BP3: the holes and grooves of boards that are not a cabinet's (a bound part's copies), checked by the
    cabinets' rules. ``owner`` has ``parts()`` (CabinetPart-like boards with their roles, sizes and thickness axes)."""
    builder = _Builder(owner, 0.0)
    builder.plan.holes = list(holes)
    builder.plan.grooves = list(grooves)
    _check_collisions_and_bounds(builder)
    return builder.plan


# --- stage BP3: holes and grooves as plain data (stored in FreeCAD, read back by the outputs) -------------------
def hole_data(hole: Hole) -> dict:
    data = {"role": hole.role, "purpose": hole.purpose, "face": hole.face, "origin": list(hole.origin),
            "direction": list(hole.direction), "diameter": hole.diameter, "depth": hole.depth}
    if hole.through:
        data["through"] = True
    if hole.counter_diameter:
        data["counter"] = [hole.counter_diameter, hole.counter_depth]
    if hole.joint:
        data["joint"] = hole.joint
    return data


def hole_from_data(data: dict) -> Hole:
    counter = data.get("counter") or (0.0, 0.0)
    return Hole(str(data["role"]), str(data["purpose"]), str(data["face"]),
                tuple(float(v) for v in data["origin"]), tuple(float(v) for v in data["direction"]),
                float(data["diameter"]), float(data["depth"]), bool(data.get("through", False)),
                float(counter[0]), float(counter[1]), str(data.get("joint", "")))


def groove_data(groove: Groove) -> dict:
    data = {"role": groove.role, "face": groove.face, "low": list(groove.low), "high": list(groove.high)}
    if groove.kind:
        data["kind"] = groove.kind
    if groove.cutter:
        data["cutter"] = groove.cutter
    return data


def groove_from_data(data: dict) -> Groove:
    return Groove(str(data["role"]), str(data["face"]), tuple(float(v) for v in data["low"]),
                  tuple(float(v) for v in data["high"]), str(data.get("kind", "")), float(data.get("cutter", 0.0)))


def model_extra(model: dict) -> tuple:
    """The holes and grooves bound parts make in an inspected cabinet (``joint_holes``/``joint_grooves``; none in
    projects without bound-part joints)."""
    holes = tuple(hole_from_data(item) for item in model.get("joint_holes", ()) or ())
    grooves = tuple(groove_from_data(item) for item in model.get("joint_grooves", ()) or ())
    return holes + grooves


def model_plan(model: dict, spec: Cabinet | None = None) -> DrillingPlan:
    """The drilling plan of an inspected cabinet: its own holes and those of the bound parts' joints (stage BP3)."""
    spec = spec if spec is not None else Cabinet.of(model["parameters"])
    return drilling_plan(spec, (model.get("placement") or {}).get("z", 0.0), model_extra(model))


def hole_signature(plan: DrillingPlan) -> str:
    """Stable text summary used to detect stale 3D holes (and grooves)."""
    import hashlib
    text = "|".join(f"{h.role}:{h.face}:{h.origin}:{h.direction}:{h.diameter}:{h.depth}:{h.counter_diameter}"
                    for h in plan.holes)
    if plan.grooves:
        text += "|" + "|".join(f"{g.role}:{g.face}:{g.low}:{g.high}" for g in plan.grooves)
    if plan.profiles:
        text += "|" + "|".join(f"{p.role}:{p.kind}:{p.face}:{p.edge}:{p.size}" for p in plan.profiles)
    return hashlib.sha256(text.encode()).hexdigest()[:16]
