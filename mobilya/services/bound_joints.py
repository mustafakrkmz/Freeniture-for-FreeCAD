"""The joints of the bound parts in the outputs (stage BP3), and the workshop's joint rule sets. Pure Python.

An inspected project (``inspect_project``: cabinets, room, solid-wood pieces, bound parts) is planned again whenever it
is read (``plan_project``): the bound parts are solved in dependency order and their joints planned against the
cabinets' own holes (``domain.bound.joints``). ``attach`` writes the result into the project as every output reads it:

- a cabinet gets ``joint_holes`` / ``joint_grooves`` (the holes and grooves the joints make in its boards, part-local),
  so ``drilling.model_plan`` gives its drilling plan with them (3D, drilling plan PDF, CNC, hole list, JSON, labels);
- a bound part gets ``joints``: what every face of every copy got (rule, part met, state, reason), the holes and
  grooves of its copies, the hardware lines and the problems; and ``stale`` when its 3D holes no longer match
  (``JointSignature``, written by the CAD layer).

``drilled`` turns the bound parts with holes into drilling-plan entries (``DrilledBound``), so the drilling plan PDF,
the hole list, the DXF/G-code face programs, the edge and horizontal programs, the sheet programs and woodWOP read them
like a cabinet's panels. A project without joint rules is left exactly as it is.

The workshop's own rule sets live in ``<user data>/Freeniture/joint_sets.json`` (format ``mobilya-joint-sets``, written
atomically; an own set with a shipped key wins; nothing replaced without ``replace``).
"""
from dataclasses import asdict, replace
import json
from pathlib import Path
from typing import Any, Iterable

from mobilya.domain.bound import rules as joint_rules
from mobilya.domain.bound.joints import Boards, JointPlan, board_part, plan_joints, refusal
from mobilya.domain.bound.rules import DEFAULT_SET, DEFAULT_SETS, JointSet
from mobilya.domain.bound.scene import Scene, bound_owner, scene_of
from mobilya.domain.bound.solver import Input, Memory, Solution, solution_boxes, solve_all
from mobilya.domain.bound.spec import BoundPart
from mobilya.domain.drilling import Groove, Hole, checked_plan, groove_data, groove_from_data, hole_data, \
    hole_from_data
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

FILE_NAME = "joint_sets.json"
PREFERENCE = "bound_joint_set"
AXIS = "XYZ"


# ---------------------------------------------------------------------------------------------- planning
def has_joints(project: dict[str, Any] | None) -> bool:
    """Whether any bound part of an inspected project has joint rules."""
    for model in (project or {}).get("bound", []) or []:
        if "error" not in model and (model.get("spec") or {}).get("joints"):
            return True
    return False


def cabinets_of(project: dict[str, Any]) -> dict[str, tuple]:
    """{FreeCAD name: (specification, elevation)} of the cabinets of a project (their own holes)."""
    from mobilya.domain.cabinet import Cabinet
    found = {}
    for model in project.get("cabinets", []) or []:
        try:
            found[model["name"]] = (Cabinet.of(model["parameters"]), float((model.get("placement") or {}).get("z", 0.0)))
        except (KeyError, TypeError, ValueError):
            continue
    return found


def solved(project: dict[str, Any], replaced: dict[str, BoundPart] | None = None
           ) -> tuple[Scene, list[Solution], dict[str, Solution]]:
    """(the scene with every bound board, the solutions in dependency order, by name) of an inspected project;
    ``replaced``: specifications to use instead of the models' (a part being edited; "__new__" adds one)."""
    from mobilya.services import bound as service
    replaced = dict(replaced or {})
    models = service.parts(project)
    names = [m["name"] for m in models]
    scene = scene_of(project, without=names)
    inputs = []
    for model in models:
        spec = replaced.pop(model["name"], None) or service.spec_of(model)
        inputs.append(Input(model["name"], spec, Memory.from_json(model.get("memory"))))
    for name, spec in replaced.items():
        inputs.append(Input(name, spec, Memory()))
    results, ordered = solve_all(scene, inputs)
    full = scene.copy()
    for name in ordered:
        solution = results[name]
        if solution.ok and solution.copies:
            full.add(bound_owner(name, solution.spec.label or tr("Bound part"), solution.host.frame, native=False),
                     solution_boxes(solution))
    return full, [results[name] for name in ordered], results


def plan_project(project: dict[str, Any], replaced: dict[str, BoundPart] | None = None) -> JointPlan:
    scene, solutions, _ = solved(project, replaced)
    return plan_joints(scene, solutions, cabinets_of(project))


def check_part(project: dict[str, Any], spec: BoundPart, name: str | None = None) -> JointPlan | None:
    """Refuse (ValueError) a new or changed bound part whose joints cannot be made: a face whose joint would meet
    another hole, an explicit per-face rule that does not fit, or a joint of another part it would take away."""
    others = [m for m in (project or {}).get("bound", []) or [] if "error" not in m]
    if spec.joints is None and not any((m.get("spec") or {}).get("joints") for m in others):
        return None
    key = name or "__new__"
    before = plan_project(project) if any((m.get("spec") or {}).get("joints") for m in others) else None
    after = plan_project(project, {key: spec})
    problem = refusal(before, after, key)
    if problem:
        raise ValueError(problem)
    return after


def attach(project: dict[str, Any], plan: JointPlan | None = None) -> dict[str, Any]:
    """The joints written into an inspected project (in place; returned): see the module text. Nothing changes in a
    project whose bound parts have no joint rules."""
    if not has_joints(project):
        return project
    try:
        plan = plan or plan_project(project)
    except (ValueError, KeyError, TypeError) as exc:     # never hide the project because of a joint
        for model in project.get("bound", []) or []:
            if "error" not in model and (model.get("spec") or {}).get("joints"):
                model["joints"] = {"faces": [], "holes": {}, "grooves": {}, "items": [], "problems": [str(exc)],
                                   "notes": [str(exc)], "signature": ""}
        return project
    for model in project.get("cabinets", []) or []:
        extra = plan.extra(model["name"])
        holes = [hole_data(item) for item in extra if isinstance(item, Hole)]
        grooves = [groove_data(item) for item in extra if isinstance(item, Groove)]
        if holes:
            model["joint_holes"] = holes
        if grooves:
            model["joint_grooves"] = grooves
    for model in project.get("bound", []) or []:
        if "error" in model:
            continue
        name = model["name"]
        if name not in plan.faces:
            continue
        roles = [copy["role"] for copy in model.get("copies", ())]
        model["joints"] = {
            "faces": [face.to_json() for face in plan.face_list(name)],
            "holes": {role: [hole_data(h) for h in plan.holes(name, role)] for role in roles if plan.holes(name, role)},
            "grooves": {role: [groove_data(g) for g in plan.grooves(name, role)] for role in roles
                        if plan.grooves(name, role)},
            "items": [asdict(item) for item in plan.items(name)],
            "problems": plan.messages(name), "notes": plan.messages(name, False),
            "signature": plan.signature(name)}
        stored = model.get("joint_signature")
        if stored is not None and stored != model["joints"]["signature"]:
            model["stale"] = True
    # A bound part without rules can still receive holes (another part's joints into it).
    for model in project.get("bound", []) or []:
        if "error" in model or "joints" in model:
            continue
        roles = [copy["role"] for copy in model.get("copies", ())]
        holes = {role: [hole_data(h) for h in plan.holes(model["name"], role)] for role in roles
                 if plan.holes(model["name"], role)}
        grooves = {role: [groove_data(g) for g in plan.grooves(model["name"], role)] for role in roles
                   if plan.grooves(model["name"], role)}
        if holes or grooves:
            model["joints"] = {"faces": [], "holes": holes, "grooves": grooves, "items": [], "problems": [],
                               "notes": [], "signature": plan.signature(model["name"])}
    return project


# ---------------------------------------------------------------------------------------------- what is read
def joints_of(model: dict[str, Any]) -> dict[str, Any]:
    return model.get("joints") or {}


def copy_holes(model: dict[str, Any], role: str) -> list[Hole]:
    return [hole_from_data(item) for item in joints_of(model).get("holes", {}).get(role, ())]


def copy_grooves(model: dict[str, Any], role: str) -> list[Groove]:
    return [groove_from_data(item) for item in joints_of(model).get("grooves", {}).get(role, ())]


def hole_count(model: dict[str, Any], role: str) -> int:
    return len(joints_of(model).get("holes", {}).get(role, ()))


def items(models: Iterable[dict[str, Any]]) -> list:
    """The hardware lines of the joints of every bound part."""
    from mobilya.domain.hardware import HardwareItem
    found = []
    for model in models:
        for item in joints_of(model).get("items", ()):
            found.append(HardwareItem(**item))
    return found


def notes(models: Iterable[dict[str, Any]]) -> list[str]:
    """Joints that were not made (for the drilling notes and the report)."""
    lines = []
    for model in models:
        lines += [f"⚠ {text}" for text in joints_of(model).get("problems", ())]
    return lines


def _banded(model: dict[str, Any], board: Any) -> tuple[str, ...]:
    faces = model.get("faces") or {}
    found = []
    for face in board.bands():
        if face in faces:
            axis, sign = faces[face]
            found.append(f"{AXIS[int(axis)]}{'+' if int(sign) > 0 else '-'}")
    return tuple(found)


def boards_of(model: dict[str, Any]) -> Boards:
    """A bound part's copies as the drilling model reads boards (host frame, banded faces known)."""
    from mobilya.services import bound as service
    parts = []
    axes = model.get("axes") or {}
    for copy in model.get("copies", ()):
        board = service.board_of(model, copy)
        thickness = int(axes.get("t", board.axes.get("t", 2)))
        parts.append(board_part(copy["role"], service.copy_name(model, copy["role"]), copy["position_mm"],
                                copy["size_mm"], thickness, copy.get("material") or board.spec.panel.material,
                                board.band_thickness, _banded(model, board), copy.get("outline"),
                                tuple(board.bands())))
    return Boards(parts)


def joints_text(model: dict[str, Any]) -> str:
    """"Cam lock (Minifix + dowel): left end, right end · Shelf pins: …" (the faces of the first copy)."""
    from mobilya.domain.bound.joints import kind_name
    faces = [f for f in joints_of(model).get("faces", ()) if f.get("state") == "made"]
    if not faces:
        return ""
    first = faces[0]["copy"]
    groups: dict[str, list[str]] = {}
    for face in faces:
        if face["copy"] == first:
            groups.setdefault(face["rule"], []).append(face["name"])
    return " · ".join(f"{kind_name(kind)}: {', '.join(names)}" for kind, names in groups.items())


def drilled(models: Iterable[dict[str, Any]], project_code: str = "", canvas: str | None = None,
            host: str | None = None) -> list:
    """The bound parts with holes or grooves as drilling-plan entries (``DrilledBound``), in the order given; with
    ``canvas`` only that canvas's boards, with ``host`` only those placed in that cabinet; numbered as in the whole
    project."""
    from mobilya.services import bound as service
    from mobilya.services.drilling_export import DrilledBound
    models = [m for m in models if "error" not in m]
    units = service.unit_ids(models, project_code) if project_code else {}
    entries = []
    for model in models:
        if canvas is not None and model.get("canvas") != canvas or \
                host is not None and service.root_host(models, model) != host:
            continue
        data = joints_of(model)
        if not data.get("holes") and not data.get("grooves"):
            continue
        boards = boards_of(model)
        holes = [h for copy in model.get("copies", ()) for h in copy_holes(model, copy["role"])]
        grooves = [g for copy in model.get("copies", ()) for g in copy_grooves(model, copy["role"])]
        plan = checked_plan(boards, holes, grooves)
        label = str(model.get("label", "") or model.get("name", "")).replace(" ✎", "").strip()
        entries.append(DrilledBound(label, boards, plan, units.get(model.get("name", ""), ""), joints_text(model)))
    return entries


def large_face_work(model: dict[str, Any], role: str) -> bool:
    """Whether the joints drill or groove a large face of a copy (then its drilled entry carries its face program)."""
    axis = AXIS[int((model.get("axes") or {}).get("t", 2))]
    data = joints_of(model)
    return any(item["face"][0] == axis for item in data.get("holes", {}).get(role, ())) or \
        any(item["face"][0] == axis for item in data.get("grooves", {}).get(role, ()))


def copy_holes_json(model: dict[str, Any], role: str) -> dict[str, Any]:
    """The holes and grooves of a copy as the project JSON writes a panel's (seen on their faces from outside); empty
    without joints."""
    if not copy_holes(model, role) and not copy_grooves(model, role):
        return {}
    boards = boards_of(model)
    plan = checked_plan(boards, copy_holes(model, role), copy_grooves(model, role))
    holes, grooves = [], []
    for view in plan.face_views(role) if role in plan.roles() else []:
        for u, v, hole in view.points:
            holes.append({"face": view.face, "x": _n(u), "y": _n(v), "diameter": _n(hole.diameter),
                          "depth": _n(hole.depth), "through": hole.through, "purpose": hole.purpose,
                          "counter_diameter": _n(hole.counter_diameter), "counter_depth": _n(hole.counter_depth),
                          "angled": hole.angled})
        for u0, v0, u1, v1, groove in view.grooves:
            grooves.append({"face": view.face, "x0": _n(u0), "y0": _n(v0), "x1": _n(u1), "y1": _n(v1),
                            "width": _n(groove.width), "depth": _n(groove.depth)})
    data: dict[str, Any] = {}
    if holes:
        data["holes"] = holes
    if grooves:
        data["grooves"] = grooves
    return data


def _n(value: float) -> float:
    return round(float(value), 3)


def face_rows(model: dict[str, Any]) -> list[dict[str, Any]]:
    """What the faces of the first copy got (the panel's list, bound_describe)."""
    faces = joints_of(model).get("faces", ())
    if not faces:
        return []
    first = faces[0]["copy"]
    return [face for face in faces if face["copy"] == first]


def preview(project: dict[str, Any] | None, spec: BoundPart, name: str | None = None) -> tuple[JointPlan, str]:
    """The joints a bound part being edited in the panel would get (and its key in the plan)."""
    key = name or "__new__"
    return plan_project(project or {}, {key: spec}), key


def solution_plan(solution: Solution, plan: JointPlan, key: str) -> Any:
    """The drilling plan of a solved bound part's copies (the Holes tab while it is edited)."""
    label = solution.spec.label or tr("Bound part")
    several = len(solution.copies) > 1
    parts = [board_part(copy.role, f"{label} ({copy.index})" if several else label, [v.value for v in copy.low],
                        copy.size, solution.axes["t"], solution.spec.panel.material) for copy in solution.copies]
    holes = [h for copy in solution.copies for h in plan.holes(key, copy.role)]
    grooves = [g for copy in solution.copies for g in plan.grooves(key, copy.role)]
    return checked_plan(Boards(parts), holes, grooves)


def faces_text(rows: Iterable[Any]) -> str:
    """"Cam lock (Minifix + dowel): left end, right end · …" of planned faces (``FaceJoint``s of one copy)."""
    from mobilya.domain.bound.joints import kind_name
    groups: dict[str, list[str]] = {}
    for row in rows:
        if row.state == "made":
            groups.setdefault(row.kind, []).append(row.word)
    return " · ".join(f"{kind_name(kind)}: {', '.join(names)}" for kind, names in groups.items())


# ---------------------------------------------------------------------------------------------- rule sets
def own_sets(data_dir: Path) -> list[JointSet]:
    """The workshop's own rule sets (an unreadable file is reported, never silently replaced)."""
    path = Path(data_dir) / FILE_NAME
    if not path.is_file():
        return []
    try:
        return joint_rules.read_library(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The joint rule file could not be read: {path}", path=str(path))) from exc


def library(data_dir: Path) -> list[JointSet]:
    """Every rule set: the shipped ones and the workshop's own."""
    try:
        own = own_sets(data_dir)
    except FurnitureError:
        own = []
    return joint_rules.merged(DEFAULT_SETS, own)


def default_set(prefs: Any, sets: list[JointSet] | None = None, data_dir: Path | None = None) -> JointSet:
    sets = sets if sets is not None else library(data_dir) if data_dir is not None else list(DEFAULT_SETS)
    key = prefs.get(PREFERENCE, DEFAULT_SET.key) if prefs is not None else DEFAULT_SET.key
    return joint_rules.find(sets, key) or joint_rules.find(sets, DEFAULT_SET.key) or DEFAULT_SET


def _write_own(data_dir: Path, sets: Iterable[JointSet]) -> None:
    path = Path(data_dir) / FILE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(joint_rules.library_data(sorted(sets, key=lambda s: s.key)), ensure_ascii=False,
                                    indent=1), encoding="utf-8")
    temporary.replace(path)


def save_set(data_dir: Path, item: JointSet, replace_existing: bool = False) -> str:
    """Add the workshop's own rule set; one with the same key and other values only with ``replace_existing``.
    Returns "added", "replaced" or "unchanged"."""
    own = own_sets(data_dir)
    item = replace(item, source="")
    current = joint_rules.find(own, item.key)
    if current == item:
        return "unchanged"
    if current is not None and not replace_existing:
        raise FurnitureError(tr("A joint rule set '{key}' already exists with other values; nothing was replaced.",
                                key=item.key))
    _write_own(data_dir, [s for s in own if s.key != item.key] + [item])
    return "replaced" if current is not None else "added"


def delete_set(data_dir: Path, key: str) -> None:
    own = own_sets(data_dir)
    if joint_rules.find(own, key) is None:
        raise FurnitureError(tr("Only the workshop's own joint rule sets can be removed; '{key}' is not one.", key=key))
    _write_own(data_dir, [s for s in own if s.key != key])


def import_sets(data_dir: Path, source: Path, replace_existing: bool = False, dry_run: bool = False):
    try:
        incoming = joint_rules.read_library(json.loads(Path(source).read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The joint rule file could not be read: {path}", path=str(source))) from exc
    except ValueError as exc:
        raise FurnitureError(str(exc)) from exc
    result = joint_rules.import_sets(own_sets(data_dir), incoming, replace_existing)
    if not dry_run and (result.added or result.replaced):
        _write_own(data_dir, result.sets)
    return result


def write_sets(target: Path, sets: Iterable[JointSet], name: str = "") -> str:
    """A joint rule file (created exclusively: an existing file is never overwritten)."""
    try:
        with Path(target).open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(joint_rules.library_data(sets, name), stream, ensure_ascii=False, indent=1)
            stream.write("\n")
    except FileExistsError as exc:
        raise FurnitureError(tr("The file already exists; nothing was overwritten.")) from exc
    return str(target)


def set_row(item: JointSet) -> dict[str, Any]:
    return {**item.to_json(), "title": item.title, "own": item.source != "catalogue"}


__all__ = ["attach", "boards_of", "check_part", "default_set", "drilled", "face_rows", "has_joints", "items",
           "joints_text", "library", "notes", "own_sets", "plan_project", "preview", "save_set", "set_row", "solved"]
