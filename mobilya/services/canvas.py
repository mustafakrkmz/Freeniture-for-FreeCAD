"""The furniture canvas between the design and the model (Freeniture Tuvali, phase 1). Pure Python.

What the CAD layer (and the in-memory CAD of the tests) does with a design is decided here once:

* ``model``: a canvas as the scene and the commands read it (its design, its native values, its parameter object);
* ``wanted``: the bound parts the design asks for, by key (``D1``, ``outer:left``, ``S4:shelves``);
* ``plan``: what to create, change and delete so that every key has exactly one bound part — the canvas owns a part's
  faces, gaps and thickness; the user's own settings of it (name, panel model, edge bands, grain, joints) stay;
* ``check``: every wanted part solved against the project with the new design, before any transaction — a design whose
  parts cannot be made is refused with the part's reason, never built into a wrong shape.
"""
from dataclasses import replace
from typing import Any

from mobilya.domain.bound.spec import BoundPart
from mobilya.domain.canvas import faces
from mobilya.domain.canvas.fronts import cells
from mobilya.domain.canvas.design import Design, layout, native_values
from mobilya.i18n import tr

OWNED = ("layout", "a", "b", "thickness")          # what the canvas decides of its parts
INHERITED = ("panel", "bands", "grain", "reference", "joints")     # what a board made from another part takes over


def model(name: str, label: str, placement: dict[str, Any], parameters: str, design: Design,
          values: dict[str, float] | None = None, unit: str = "") -> dict[str, Any]:
    return {"name": name, "label": label, "placement": dict(placement), "parameters": parameters,
            "design": design.text(), "values": {**native_values(design), **(values or {})}, "unit": unit}


def wanted(design: Design, name: str, label: str = "") -> dict[str, BoundPart]:
    return {key: BoundPart.from_json({**spec, "role": "bound_1"})
            for key, spec in faces.parts(design, name, label).items()}


def merged(current: BoundPart, want: BoundPart) -> BoundPart:
    """The part as the canvas wants it, keeping what the user set on it."""
    return replace(current, **{field: getattr(want, field) for field in OWNED})


def _source(design: Design, key: str, existing: dict[str, BoundPart]) -> BoundPart | None:
    """The part a new board is made from: the run a board was joined into (``origins``: separated again), or the panel
    a piece was cut off (``D2:D4`` from ``D2``, where a joined board runs through it)."""
    origin = dict(design.origins).get(key)
    if origin in existing:
        return existing[origin]
    pieces = key.split(":")
    for end in range(len(pieces) - 1, 0, -1):
        if ":".join(pieces[:end]) in existing:
            return existing[":".join(pieces[:end])]
    return None


def plan(design: Design, name: str, label: str, existing: dict[str, BoundPart],
         like: dict[str, BoundPart] | None = None) -> list[tuple[str, str, BoundPart | None]]:
    """[(action, key, specification)]: create a key without a part, change a part whose faces moved, delete a part
    whose key the design no longer has (a merged divider, a space without shelves). A new board made from another
    part (``_source``) takes that part's settings: its panel model, edge bands, grain, reference face and joints;
    ``like``: the parts of a canvas this one copies, by key (a duplicated canvas's boards take their settings)."""
    steps: list[tuple[str, str, BoundPart | None]] = []
    want = wanted(design, name, label)
    for key, part in want.items():
        if key not in existing:
            source = (like or {}).get(key) or _source(design, key, existing)
            steps.append(("create", key, part if source is None else
                          replace(part, **{field: getattr(source, field) for field in INHERITED})))
        else:
            new = merged(existing[key], part)
            if new != existing[key]:
                steps.append(("change", key, new))
    steps += [("delete", key, None) for key in existing if key not in want]
    return steps


def beside(placement: dict[str, Any] | None, width: float, gap: float = 100.0) -> dict[str, float]:
    """The placement of a copy standing beside a canvas, to its right along the canvas's own width."""
    import math
    placement = {"x": 0.0, "y": 0.0, "z": 0.0, "rotation": 0.0, **(placement or {})}
    turn = math.radians(float(placement.get("rotation", 0.0)))
    step = width + gap
    return {**placement, "x": round(float(placement["x"]) + step * math.cos(turn), 3),
            "y": round(float(placement["y"]) + step * math.sin(turn), 3)}


def rekeyed(design: Design, name: str, label: str, keys: set[str]) -> dict[str, str]:
    """{old key: new key} of the parts that become another board of the design (a side made an upright when an arm
    grows, and back): each keeps its part — its name, production ID, material, edge bands, joints. Only a key the
    design no longer asks for moves, onto one it asks for that has no part yet."""
    want = set(wanted(design, name, label))
    current = {key: key for key in keys}                    # key now -> the part's key before
    for old, new in design.renamed:
        if old in current and old not in want and new in want and new not in current:
            current[new] = current.pop(old)
    return {before: now for now, before in current.items() if before != now}


def own_parts(project: dict[str, Any], name: str) -> dict[str, dict[str, Any]]:
    """{key: inspected bound part} of the canvas's own parts."""
    return {m["canvas_key"]: m for m in (project or {}).get("bound", []) or []
            if m.get("canvas") == name and m.get("canvas_key") and "error" not in m}


def check(project: dict[str, Any], name: str, label: str, placement: dict[str, Any], parameters: str,
          design: Design) -> None:
    """Refuse (ValueError) a design whose parts cannot be made in this project."""
    from mobilya.domain.bound.scene import scene_of
    from mobilya.domain.bound.solver import solve
    layout(design)
    planned = dict(project or {})
    planned["canvases"] = [m for m in planned.get("canvases", []) or [] if m.get("name") != name] + [
        model(name, label, placement, parameters, design)]
    own = own_parts(project, name)
    scene = scene_of(planned, without=[m["name"] for m in own.values()])
    for key, part in wanted(design, name, label).items():
        solution = solve(scene, part, "", None, "", True)
        if not solution.ok:
            raise ValueError(tr("{part}: {problem}", part=part.label or key, problem=solution.problems[0]))


ATTACH_SIDES = ("right", "left")


def attached_terms(host: dict[str, Any], side: str) -> dict[str, Any]:
    """Phase 4, a second work plane: where a canvas attached to the right or left end of another stands — turned a
    quarter towards the front, its back end at the host's back (an L). ``{"rotation", "x", "y", "z"}``: the rotation
    and, per axis, the coefficients of the host's Width, its Depth and the attached canvas's own Width, added to the
    host's placement — the CAD layer writes them as expressions (one way: the host never follows)."""
    import math
    if side not in ATTACH_SIDES:
        raise ValueError(tr("A canvas is attached to the right or the left end of another."))
    angle = float((host.get("placement") or {}).get("rotation", 0.0))
    c, s = (round(f(math.radians(angle)), 12) for f in (math.cos, math.sin))
    if side == "right":                 # its left end at the host's back right corner: (Width, Depth) of the host
        return {"rotation": (angle - 90.0) % 360, "x": (c, -s, 0.0), "y": (s, c, 0.0), "z": (0.0, 0.0, 0.0)}
    # its right end at the host's back left corner: (0, Depth - its own Width) in the host's frame
    return {"rotation": (angle + 90.0) % 360, "x": (0.0, -s, s), "y": (0.0, c, -c), "z": (0.0, 0.0, 0.0)}


def placed(placement: dict[str, Any] | None, old: Design, new: Design, shift: float | None = None) -> dict[str, float]:
    """The canvas's placement after a change: the body S1 keeps its place in the room — an arm grown on the left
    moves the canvas's origin to the left by as much (along the canvas's own x). ``shift``: the origin moves by this
    instead (the furniture pulled on the left, ``design.push``: its new left side)."""
    import math
    from mobilya.domain.canvas.design import body_left
    result = {key: float((placement or {}).get(key, 0.0)) for key in ("x", "y", "z", "rotation")}
    delta = body_left(new) - body_left(old) if shift is None else -shift
    if abs(delta) > 1e-6:
        turn = math.radians(result["rotation"])
        result["x"] -= delta * math.cos(turn)
        result["y"] -= delta * math.sin(turn)
    return result


BESIDE = 300.0              # mm: a canvas copy stands this far to the right of its source


def import_source(project: dict[str, Any] | None, names: list[str], boxes_of, choices: dict[str, str] | None = None,
                  place: str = "beside"):
    """(result, placement, label) of bringing a model onto a canvas ("Edit in canvas"): a Freeniture cabinet by its own
    parts and parameters, anything else by the boxes of its solids (``boxes_of(names)``: the CAD layer's
    ``board_boxes``). The copy stands beside the source (``place`` "beside") or on it ("same")."""
    import math
    from mobilya.domain.canvas import importer
    project = project or {}
    names = [n for n in names if n]
    if not names:
        raise ValueError(tr("Select the furniture to bring onto a canvas (a cabinet, or the boards of a model)."))
    canvases = {m["name"] for m in project.get("canvases", []) or []}
    own = {m["name"] for m in project.get("bound", []) or [] if m.get("canvas")}
    if set(names) & (canvases | own):
        raise ValueError(tr("This is a canvas already: edit it on the canvas page."))
    cabinets = {m["name"]: m for m in project.get("cabinets", []) or []}
    if len(names) == 1 and names[0] in cabinets:
        model = cabinets[names[0]]
        boards, defaults, notes = importer.cabinet_source(model["parameters"])
        result = importer.from_boards(boards, choices, defaults, notes)
        base = {key: float((model.get("placement") or {}).get(key, 0.0)) for key in ("x", "y", "z", "rotation")}
        label = tr("{source} (canvas)", source=model.get("label") or model["name"])
    else:
        if set(names) & set(cabinets):
            raise ValueError(tr("Bring one cabinet at a time onto a canvas (or select boards that are no cabinet)."))
        boards = [importer.Board(b["name"], tuple(b["box"]), b.get("hint", ""), bool(b.get("exact", True)))
                  for b in boxes_of(names)]
        if not boards:
            raise ValueError(tr("The selection has no solid to make a canvas of."))
        result = importer.from_boards(boards, choices)
        base = {"x": 0.0, "y": 0.0, "z": 0.0, "rotation": 0.0}
        label = tr("{source} (canvas)", source=boards[0].name.split(" (")[0] if len(names) == 1 else tr("Model"))
    turn = math.radians(base["rotation"])
    dx, dy, dz = result.origin
    if place == "beside":
        dx += result.design.width + BESIDE
    placement = {"x": base["x"] + dx * math.cos(turn) - dy * math.sin(turn),
                 "y": base["y"] + dx * math.sin(turn) + dy * math.cos(turn), "z": base["z"] + dz,
                 "rotation": base["rotation"]}
    return result, placement, label


def attached_placement(host: dict[str, Any], side: str, width: float) -> dict[str, float]:
    """The placement those terms give now (the host's values and the attached canvas's width)."""
    terms = attached_terms(host, side)
    placement = host.get("placement") or {}
    values = host.get("values") or {}
    result = {"rotation": terms["rotation"]}
    for axis in ("x", "y", "z"):
        w, d, own = terms[axis]
        result[axis] = float(placement.get(axis, 0.0)) + w * float(values.get("Width", 0.0)) +             d * float(values.get("Depth", 0.0)) + own * width
    return result


def hinge_rule(project: dict[str, Any] | None):
    """The number of hinges the project's own production rules give a door (height, width, thickness), or None."""
    from mobilya.domain.production_rules import _decide
    from mobilya.services.production_rules import project_library
    library = project_library(project)
    if library is None:
        return None
    rules = [r for r in library.rules_of(library.sets[0]) if r.enabled and r.target == "door"]
    if not rules:
        return None

    def rule(height: float, width: float, thickness: float) -> int | None:
        found, value, _, conflict = _decide([("project", rules)], {"height": height, "width": width,
                                                                  "thickness": thickness})
        return int(value) if found is not None and value is not None and not conflict else None
    return rule


def attach_fronts(project: dict[str, Any]) -> dict[str, Any]:
    """Phase 3: the holes and the hardware of the canvases' doors and drawers written into their bound parts' joints
    (in place; returned), as every output reads a joint's: the drilling plan, the hole list, the CNC programs, the
    hardware list and the cost. A project without fronts on a canvas is left as it is."""
    from dataclasses import asdict
    from mobilya.domain.canvas import fronts
    from mobilya.domain.drilling import checked_plan, hole_data
    from mobilya.services.bound_joints import Boards, boards_of, copy_grooves, copy_holes
    canvases = [m for m in (project or {}).get("canvases", []) or [] if not m.get("problem")]
    rule = hinge_rule(project) if canvases else None
    for canvas in canvases:
        try:
            design = Design.from_json(canvas["design"])
        except (KeyError, TypeError, ValueError):
            continue
        if not any(s.function in ("doors", "drawers") for s in design.leaves()):
            continue
        try:
            solved = layout(design, "", canvas.get("values") or {})
        except ValueError:
            continue
        own = own_parts(project, canvas["name"])
        boards = {key: boards_of(model).parts() for key, model in own.items() if model.get("copies")}
        write_plan(own, fronts.plan(design, solved, boards, rule), design.fronts)
    return project


def write_plan(own: dict[str, dict[str, Any]], result: Any, settings: Any) -> None:
    """A fronts plan (``canvas.fronts.Plan``) written into the joints of the boards it drills (``own``: key → bound
    part model, in place): the holes, the hardware lines and what could not be done; a front's hole that meets another
    hole of the same board is reported."""
    from dataclasses import asdict
    from mobilya.domain.canvas import fronts
    from mobilya.domain.drilling import checked_plan, hole_data
    from mobilya.services.bound_joints import Boards, boards_of, copy_grooves, copy_holes
    for key, by_role in result.holes.items():
        model = own.get(key)
        if model is None:
            continue
        joints = model.setdefault("joints", {"faces": [], "holes": {}, "grooves": {}, "items": [],
                                             "problems": [], "notes": [], "signature": ""})
        holes = joints.setdefault("holes", {})
        for role, items in by_role.items():
            holes.setdefault(role, []).extend(hole_data(h) for h in items)
    for key, counts in result.counts.items():
        model = own.get(key)
        if model is not None:
            joints = model.setdefault("joints", {"faces": [], "holes": {}, "grooves": {}, "items": [],
                                                 "problems": [], "notes": [], "signature": ""})
            joints.setdefault("items", []).extend(asdict(item) for item in fronts.items(settings, counts))
    for key, texts in result.problems.items():
        model = own.get(key)
        if model is not None:
            joints = model.setdefault("joints", {"faces": [], "holes": {}, "grooves": {}, "items": [],
                                                 "problems": [], "notes": [], "signature": ""})
            joints.setdefault("problems", []).extend(texts)
    # A front's hole that meets another hole of the same board (a joint the user gave a canvas board) is reported.
    for key in result.holes:
        model = own.get(key)
        if model is None:
            continue
        parts = boards_of(model)
        holes = [h for copy in model.get("copies", ()) for h in copy_holes(model, copy["role"])]
        grooves = [g for copy in model.get("copies", ()) for g in copy_grooves(model, copy["role"])]
        checked = checked_plan(Boards(parts.parts()), holes, grooves)
        texts = [issue.message for issue in checked.issues if issue.code in ("collision", "outside",
                                                                             "groove_clash")]
        if texts:
            model["joints"].setdefault("problems", []).extend(t for t in texts
                                                              if t not in model["joints"]["problems"])


def drilling(project: dict[str, Any] | None, name: str):
    """The drilling plan of a canvas's own boards together (the Holes tab while the canvas is the one chosen): every
    board once — a shared panel is one part — and never a space, which is only a face. None without boards."""
    from mobilya.domain.drilling import checked_plan
    from mobilya.services.bound_joints import Boards, boards_of, copy_grooves, copy_holes
    own = [m for m in own_parts(project or {}, name).values() if m.get("copies")]
    if not own:
        return None
    parts = [part for model in own for part in boards_of(model).parts()]
    holes = [h for model in own for copy in model["copies"] for h in copy_holes(model, copy["role"])]
    grooves = [g for model in own for copy in model["copies"] for g in copy_grooves(model, copy["role"])]
    return checked_plan(Boards(parts), holes, grooves)


def describe(model_: dict[str, Any], project: dict[str, Any] | None = None) -> dict[str, Any]:
    """The canvas in numbers: every space (its clear size), every divider (where it stands, what it is), the parts."""
    design = Design.from_json(model_["design"])
    solved = layout(design, "", model_.get("values") or {})
    spaces = []
    for space in design.spaces:
        region = solved.regions[space.id]
        spaces.append({"id": space.id, "parent": space.parent, "split_by": space.divider, "function": space.function,
                       "shelves": space.shelves,
                       "clear_mm": [round(hi.value - lo.value, 1) for lo, hi in region.clear],
                       "from_mm": [round(lo.value, 1) for lo, _ in region.clear]})
        if space.fronts:
            spaces[-1].update(fronts=space.fronts, hinge=space.hinge)
    dividers = [{"id": d.id, "space": d.space, "axis": d.axis, "rule": d.rule, "value": d.value, "kind": d.kind,
                 "thickness": d.thickness, "low": d.low, "high": d.high,
                 "at_mm": round(solved.lines[d.id].at.value, 1)} for d in design.dividers]
    parts = {key: {"name": m["name"], "label": m.get("label", ""), "state": m.get("state", ""),
                   "boards": [{"size_mm": c.get("size_mm"), "position_mm": c.get("position_mm")}
                              for c in m.get("copies", ())]}
             for key, m in own_parts(project or {}, model_["name"]).items()}
    return {"name": model_["name"], "label": model_.get("label", ""), "size_mm": [design.width, design.height,
                                                                                 design.depth],
            "outer": dict(design.outer), "spaces": spaces, "dividers": dividers, "parts": parts,
            "history": list(design.history), "top": [list(p) for p in design.top], "plinth": design.plinth,
            "attached_to": model_.get("attached_to", ""), "placement": dict(model_.get("placement") or {}),
            "fronts": design.fronts.to_json(), "front_cells": [
                {"part": cell.key, "kind": cell.kind, "space": cell.space, "hinge": cell.hinge, "board": cell.board,
                 "hinge_type": cell.arm, "size_mm": [round(cell.size(i), 1) for i in range(3)]}
                for cell in cells(design, solved) if cell.kind != "box"]}
