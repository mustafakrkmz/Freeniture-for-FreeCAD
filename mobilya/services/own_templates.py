"""The workshop's own templates (stage BP5): saving a design, making it again, the library. Pure Python.

**Saving** (``capture``): from an inspected project (``inspect_project`` with ``solids``, ``room``, ``bound`` and
``face_boxes``) and a selection — cabinets, bound parts, a box of faces, or the whole project — Freeniture collects the
bound parts (those of the chosen cabinets, and every bound part a chosen one stands on) and names their faces by the
template's slots. A face of anything outside (a wall of the room, the floor, another cabinet, a free plane) is refused
with the reason — or, when asked (``outside="box"``) and possible, turned into a face of a box of faces: the walls,
floor and ceiling around a niche become the box the parts stand in. Before anything is written the template is made
again at its own sizes, in a project of its own, and every board is compared with the original (place, size, edges,
grain) and every joint (rule, outcome, holes): only a template that rebuilds identically is saved.

**Making it again** (``plan``): the template with the values given is placed (the main cabinet where the panel or the
command puts it, the box of faces at its position) and solved against the project, so every refusal comes before any
FreeCAD transaction; the CAD layer then builds it in one Undo step (``cad.own_templates``).

**The library**: ``<user data>/Freeniture/own_templates.json`` (format ``mobilya-own-templates``), written atomically, the
previous file kept as ``own_templates.json.bak``; saving a template with a key that exists, importing a template that
differs from the workshop's own, are refused unless replace (or as a copy). Export writes a new file.
"""
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Iterable

from mobilya.domain.bound import templates as model
from mobilya.domain.bound.geometry import AXES, Frame, Lin
from mobilya.domain.bound.scene import scene_of
from mobilya.domain.bound.solver import Host, NotParallel, order, plane_in
from mobilya.domain.bound.spec import BoundPart, FaceRef, MAX_COUNT, MAX_GAP, MAX_STEP
from mobilya.domain.bound.templates import BOX, BOX_ROLE, Instance, OwnTemplate, Parameter, Target, TemplateBox, \
    TemplateCabinet, TemplatePart
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

FILE_NAME = "own_templates.json"
SAME = 1e-4                 # mm: a rebuilt board this close to the original is the same board
PREFIX = "OwnTemplate"      # names of the planned objects in a dry run (never FreeCAD names)


# ---------------------------------------------------------------------------------------------- small helpers
def _parts(project: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [m for m in (project or {}).get("bound", []) or [] if "error" not in m]


def cabinet_model(name: str, label: str, spec: Any, placement: dict[str, float], number: int = 0) -> dict[str, Any]:
    """A planned cabinet shaped like an inspected one, with its parts where the domain puts them (the FreeCAD model
    has them at the same places: ``cad.cabinets._verify``)."""
    parts = [{"name": "", "label": p.display_name, "role": p.role, "size_mm": list(p.size),
              "position_mm": list(p.position), "valid": True, "solid_count": 1, "material": p.material,
              "thickness_axis": p.thickness_axis, "group": p.group} for p in spec.parts()]
    return {"name": name, "label": label, "parameters": asdict(spec), "number": number,
            "placement": {k: float(placement.get(k, 0.0)) for k in ("x", "y", "z", "rotation")},
            "parts": parts, "part_count": len(parts)}


def box_model(name: str, label: str, size: tuple[float, float, float], placement: dict[str, float],
              mode: str = "outer") -> dict[str, Any]:
    return {"name": name, "label": label, "size": [float(v) for v in size],
            "placement": {k: float(placement.get(k, 0.0)) for k in ("x", "y", "z", "rotation")}, "mode": mode}


def compose(main: dict[str, float], relative: dict[str, float]) -> dict[str, float]:
    """A place given relative to the main cabinet, in the room."""
    frame = Frame.of_placement(main)
    x, y, z = frame.world((relative.get("x", 0.0), relative.get("y", 0.0), relative.get("z", 0.0)))
    rotation = (float(main.get("rotation", 0.0)) + float(relative.get("rotation", 0.0))) % 360.0
    return {"x": _r(x), "y": _r(y), "z": _r(z), "rotation": _r(rotation)}


def relative(main: dict[str, float], other: dict[str, float]) -> dict[str, float]:
    frame = Frame.of_placement(main)
    x, y, z = frame.local((other.get("x", 0.0), other.get("y", 0.0), other.get("z", 0.0)))
    rotation = (float(other.get("rotation", 0.0)) - float(main.get("rotation", 0.0))) % 360.0
    return {"x": _r(x), "y": _r(y), "z": _r(z), "rotation": 0.0 if abs(rotation - 360) < 1e-9 else _r(rotation)}


def _r(value: float) -> float:
    value = round(float(value), 9)
    return 0.0 if value == 0 else value


def _copy_index(role: str) -> int:
    try:
        return int(str(role).rsplit("_", 1)[1])
    except (IndexError, ValueError):
        return 0


def _world_box(frame: Frame, low: Iterable[float], high: Iterable[float]) -> tuple[tuple, tuple]:
    """The world's axis-parallel box of a box of a frame (frames turn by quarter turns where it matters)."""
    low, high = list(low), list(high)
    corners = [frame.world((x, y, z)) for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])]
    return (tuple(min(c[i] for c in corners) for i in range(3)), tuple(max(c[i] for c in corners) for i in range(3)))


# ---------------------------------------------------------------------------------------------- saving
@dataclass
class Outside:
    """A face of an object outside the template: the part, its slot, the face and why it is outside."""
    name: str                     # the bound part (FreeCAD name)
    part: str                     # its name in the lists
    slot: str
    face: FaceRef
    label: str
    kind: str                     # the object's kind: cabinet, room, solid, bound, box, plane

    def text(self) -> str:
        return tr("{part} ▸ {slot}: {face}", part=self.part, slot=self.slot, face=self.label)


@dataclass
class Capture:
    """What a save would keep, or why it cannot (``problems``)."""
    template: OwnTemplate | None = None
    problems: list[str] = field(default_factory=list)
    outside: list[Outside] = field(default_factory=list)
    box_possible: bool = False
    box_reason: str = ""
    candidates: list[Parameter] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    objects: dict[str, str] = field(default_factory=dict)       # FreeCAD name -> slot
    placement: dict[str, float] = field(default_factory=dict)   # where the main host stands (rebuild check)

    @property
    def ok(self) -> bool:
        return self.template is not None and not self.problems


def capture(project: dict[str, Any], selection: Iterable[str] | None, name: str, key: str = "",
            category: str = "other", description: str = "", outside: str = "refuse",
            parameters: Iterable[dict[str, Any]] | None = None, taken: Iterable[str] = ()) -> Capture:
    """A template of the selection (None: the whole project), checked to rebuild identically. ``parameters``: the
    named parameters to expose (keys of ``candidates``) and ranges of every parameter ({key, label, min, max})."""
    result = Capture()
    project = project or {}
    title, wanted_key = name, key
    cabinets = {m["name"]: m for m in project.get("cabinets", []) or []}
    boxes = {m["name"]: m for m in project.get("face_boxes", []) or []}
    bound_all = {m["name"]: m for m in project.get("bound", []) or []}
    bound = {n: m for n, m in bound_all.items() if "error" not in m}
    if selection is None:
        seeds = list(cabinets) + list(boxes) + list(bound_all)
    else:
        seeds = list(dict.fromkeys(selection))
    if not seeds:
        result.problems.append(tr("There is nothing to save: choose a cabinet or bound parts, or the whole project."))
        return result
    for seed in seeds:
        if seed not in cabinets and seed not in boxes and seed not in bound_all:
            result.problems.append(tr("{name} is not a cabinet, a box of faces or a bound part of the project.",
                                      name=seed))
    hosts = [s for s in seeds if s in cabinets or s in boxes]
    chosen = [s for s in seeds if s in bound_all]
    if any(s in cabinets for s in hosts) and any(s in boxes for s in hosts):
        result.problems.append(tr("A template stands in cabinets or in one box of faces, not in both."))
    if sum(1 for s in hosts if s in boxes) > 1:
        result.problems.append(tr("A template stands in one box of faces."))
    if result.problems:
        return result
    specs = {n: BoundPart.from_json(m["spec"]) for n, m in bound.items()}
    changed = True
    while changed:
        changed = False
        for name in list(chosen):
            for obj in specs[name].objects() if name in specs else ():
                if obj in bound_all and obj not in chosen:
                    chosen.append(obj)
                    changed = True
        if hosts:
            inside = set(hosts) | set(chosen)
            for name, spec in specs.items():
                if name not in chosen and spec.objects() & inside:
                    chosen.append(name)
                    changed = True
    for name in chosen:
        item = bound_all[name]
        label = item.get("label", name)
        if "error" in item:
            result.problems.append(tr("{part} cannot be read: {reason}", part=label, reason=item["error"]))
        elif item.get("state") == "error":
            reason = (item.get("problems") or [tr("it cannot be built")])[0]
            result.problems.append(tr("{part} cannot be built: {reason}. Fix it before saving the template.",
                                      part=label, reason=reason))
        elif item.get("state") == "orphan" or item.get("orphans"):
            result.problems.append(tr("{part} has a face that is gone (it keeps its last size). Fix it before saving "
                                      "the template.", part=label))
        elif item.get("stale"):
            result.problems.append(tr("{part} differs from its faces (changed in FreeCAD): press ↻ Update first.",
                                      part=label))
        problems = ((item.get("joints") or {}).get("problems") or []) if "error" not in item else []
        if problems:
            result.problems.append(tr("{part}: {reason}", part=label, reason=problems[0]))
    if result.problems:
        return result
    ordered, _ = order({n: specs[n] for n in chosen})
    host_cabinets = sorted((h for h in hosts if h in cabinets), key=lambda n: (cabinets[n].get("number") or 0, n))
    host_box = next((h for h in hosts if h in boxes), None)
    # the main cabinet: the one the first bound part stands in, else the first chosen one
    main = None
    for name in ordered:
        start = specs[name].layout.start.face
        if not start.is_plane and start.object in host_cabinets:
            main = start.object
            break
    main = main or (host_cabinets[0] if host_cabinets else None)
    if main:
        host_cabinets = [main] + [n for n in host_cabinets if n != main]
    slots = {n: f"C{i}" for i, n in enumerate(host_cabinets, 1)}
    if host_box:
        slots[host_box] = BOX
    slots.update({n: f"P{i}" for i, n in enumerate(ordered, 1)})
    numbers = {n: i for i, n in enumerate(ordered, 1)}
    result.objects = dict(slots)
    scene = scene_of(project)
    for name in ordered:
        for slot, ref in specs[name].references():
            if ref.is_plane:
                result.outside.append(Outside(name, bound[name].get("label", name), slot, ref, tr("a free plane"),
                                              "plane"))
            elif ref.object not in slots:
                owner = scene.owners.get(ref.object)
                kind = owner.kind if owner is not None else ""
                result.outside.append(Outside(name, bound[name].get("label", name), slot, ref, scene.label(ref),
                                              kind))
    context = _Context(project, title, wanted_key, category, description, parameters, taken, cabinets, boxes,
                       bound, specs, ordered, slots, numbers, host_cabinets, host_box, main)
    if not chosen and not host_cabinets:
        result.problems.append(tr("There is nothing to save: choose a cabinet or bound parts, or the whole project."))
        return result
    if not result.outside:
        _assemble(result, context, {}, None, {})
        return result
    frames = _frames(scene, result.outside, [specs[n] for n in ordered])
    conversions = [_box_of(scene, result.outside, [bound[n] for n in ordered], frame) for frame in frames]
    possible = [c for c in conversions if isinstance(c, tuple)]
    result.box_possible = bool(possible) and not hosts
    if hosts and possible:
        result.box_reason = tr("A template with a cabinet cannot also stand in a box of faces.")
    elif not possible:
        result.box_reason = next((c for c in conversions if isinstance(c, str)), "")
    if outside != "box" or not result.box_possible:
        listed = "; ".join(item.text() for item in result.outside[:6])
        more = tr(" … and {count} more", count=len(result.outside) - 6) if len(result.outside) > 6 else ""
        hint = tr("Add these objects to the selection, or turn the faces into a box of faces.") \
            if result.box_possible else (result.box_reason or tr("Add these objects to the selection."))
        result.problems.append(tr("These faces are outside the template: {faces}{more}. {hint}", faces=listed,
                                  more=more, hint=hint))
        return result
    # The box takes the frame of one of the faces around it; the first frame in which every board and joint comes
    # out the same is kept (a part's host frame decides its visible edge and whether a board counts as a back).
    first: Capture | None = None
    for faces, size, place in possible:
        attempt = Capture(outside=list(result.outside), box_possible=True, objects=dict(result.objects))
        _assemble(attempt, context, faces, size, place)
        if attempt.ok:
            return attempt
        first = first or attempt
    return first


@dataclass
class _Context:
    project: dict
    title: str
    key: str
    category: str
    description: str
    parameters: Any
    taken: Any
    cabinets: dict
    boxes: dict
    bound: dict
    specs: dict
    ordered: list
    slots: dict
    numbers: dict
    host_cabinets: list
    host_box: str | None
    main: str | None


def _assemble(result: Capture, c: _Context, faces: dict[str, FaceRef], box_size: tuple | None,
              box_place: dict[str, float]) -> None:
    """The template of a capture (with the outside faces turned into ``faces`` of a box), made again and compared."""
    template_cabinets = []
    main_place = c.cabinets[c.main]["placement"] if c.main else {}
    for name in c.host_cabinets:
        item = c.cabinets[name]
        place = {"x": 0.0, "y": 0.0, "z": float(item["placement"].get("z", 0.0)), "rotation": 0.0} \
            if name == c.main else relative(main_place, item["placement"])
        template_cabinets.append(TemplateCabinet(c.slots[name], _label(item.get("label", name)),
                                                 model._plain(item["parameters"]), place))
    template_box = None
    if c.host_box:
        size = c.boxes[c.host_box]["size"]
        template_box = TemplateBox(size[0], size[1], size[2], _label(c.boxes[c.host_box].get("label", "")),
                                   c.boxes[c.host_box].get("mode", "outer"))
        box_place = dict(c.boxes[c.host_box]["placement"])
    elif box_size is not None:
        template_box = TemplateBox(*box_size, label=tr("Box of faces"))
    parts = []
    from mobilya.services import bound as bound_service
    turned = _turned_sides(c, faces, box_place) if faces else {}
    for name in c.ordered:
        spec = model.rename(c.specs[name], c.slots, c.numbers, {**faces, **turned})
        if faces and spec.bands is None and c.bound[name].get("copies"):
            # a part whose host becomes the box keeps its banded edges by name (its visible edge is the host's)
            original = c.bound[name]
            spec = replace(spec, bands=bound_service.board_of(original, original["copies"][0]).bands())
        spec = replace(spec, role=f"bound_{c.numbers[name]}", label=_label(c.bound[name].get("label", "") or spec.label))
        parts.append(TemplatePart(c.slots[name], spec))
    host = "cabinet" if template_cabinets else "box"
    main_slot = "C1" if host == "cabinet" else BOX
    sizes = _sizes(template_cabinets, template_box)
    candidates = _candidates(parts)
    result.candidates = candidates
    wanted = {str(item.get("key")): item for item in c.parameters or () if isinstance(item, dict)}
    unknown = set(wanted) - {item.key for item in candidates} - set(model.SIZE_KEYS)
    if unknown:
        result.problems.append(tr("These parameters cannot be offered: {names}.", names=", ".join(sorted(unknown))))
        return
    chosen_parameters = []
    try:
        for key in model.SIZE_KEYS:
            low, high = (model.CABINET_RANGES[key] if host == "cabinet" else model.BOX_RANGE)
            chosen_parameters.append(_ranged(Parameter(key, "length", sizes[key], min(low, sizes[key]),
                                                       max(high, sizes[key]), (Target(main_slot, key),)),
                                             wanted.get(key)))
        for candidate in candidates:
            if candidate.key in wanted:
                chosen_parameters.append(_ranged(candidate, wanted[candidate.key]))
        template = OwnTemplate(c.key or model.unique_key(c.title or "template", c.taken), c.title, host,
                               tuple(parts), tuple(chosen_parameters), tuple(template_cabinets), template_box,
                               c.description, c.category or "other", {}, "",
                               datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), _label(c.project.get("label", "")))
    except ValueError as exc:
        result.problems.append(str(exc))
        return
    # ---- does it rebuild identically?
    place = dict(main_place) if c.main else dict(box_place)
    result.placement = place
    try:
        rebuilt = build(template, {}, {}, place)
    except ValueError as exc:
        result.problems.append(tr("The template does not rebuild: {reason}", reason=str(exc)))
        return
    converted = {(c.numbers[item.name], item.slot) for item in result.outside} if faces else set()
    differences, notes = _compare(rebuilt, {n: c.bound[n] for n in c.ordered}, c.numbers, converted)
    result.notes.extend(notes)
    if differences:
        result.problems.append(tr("The template would not come out the same: {difference}",
                                  difference="; ".join(differences[:4])))
        return
    result.template = replace(template, outline=outline(rebuilt), preview=summary(rebuilt))


def _turned_sides(c: _Context, faces: dict[str, FaceRef], box_place: dict[str, float]) -> dict[str, FaceRef]:
    """A bound part's sides are named in its host's frame: when a part comes to stand in the box of faces (directly or
    on such a part) and the box is turned otherwise than its old host, the faces other parts name on it are renamed
    to the same faces in the new frame (face text → face of the template)."""
    from mobilya.domain.bound.geometry import side_axis, side_of, side_sign
    box_frame = Frame.of_placement(box_place)
    old: dict[str, Frame] = {}
    new: dict[str, Frame] = {}
    for name in c.ordered:
        old[name] = Frame.from_json(c.bound[name].get("frame"))
        start = c.specs[name].layout.start.face
        if start.text() in faces or start.is_plane:
            new[name] = box_frame
        elif start.object in new:
            new[name] = new[start.object]
        else:
            new[name] = old[name]
    renamed: dict[str, FaceRef] = {}
    for name in c.ordered:
        for _, ref in c.specs[name].references():
            if ref.is_plane or ref.object not in new or ref.text() in faces:
                continue
            before, after = old[ref.object], new[ref.object]
            if abs((before.angle - after.angle + 180) % 360 - 180) < 1e-9:
                continue
            vector = [0.0, 0.0, 0.0]
            vector[side_axis(ref.side)] = float(side_sign(ref.side))
            local = after.local_direction(before.direction(vector))
            axis = max(range(3), key=lambda i: abs(local[i]))
            side = side_of(axis, 1 if local[axis] > 0 else -1)
            renamed[ref.text()] = FaceRef(c.slots[ref.object], model.COPY_ROLE.sub(
                lambda m: f"bound_{c.numbers[ref.object]}_{m.group(2)}", ref.role), side)
    return renamed


def _frames(scene: Any, outside: list[Outside], specs: list[BoundPart]) -> list[Frame]:
    """The frames a box of faces may take: of the first part's placing face, then of the walls, then the others."""
    found: list[Frame] = []
    boxes = []
    for item in outside:
        if item.face.is_plane:
            from mobilya.domain.bound.scene import plane_box
            boxes.append(plane_box(item.face)[0])
            continue
        resolved = scene.resolve(item.face)
        if not isinstance(resolved, str):
            boxes.append(resolved.box)
    first = []
    if specs:
        start = specs[0].layout.start.face
        first = [b for b, item in zip(boxes, outside) if item.face == start]
    ordered = first + [b for b in boxes if b.group == "wall"] + boxes
    for box in ordered:
        if not any(abs((box.frame.angle - f.angle + 180) % 360 - 180) < 1e-6 for f in found):
            found.append(box.frame)
    return found


def _label(text: Any) -> str:
    return str(text or "").replace(" ✎", "").strip()[:model.MAX_NAME]


def _sizes(cabinets: list[TemplateCabinet], box: TemplateBox | None) -> dict[str, float]:
    if cabinets:
        spec = cabinets[0].cabinet()
        return {"width": float(spec.width), "height": float(spec.height), "depth": float(spec.depth)}
    return {"width": box.width, "height": box.height, "depth": box.depth}


def _candidates(parts: list[TemplatePart]) -> list[Parameter]:
    """The named parameters a template can offer: copies, steps and gaps of its bound parts."""
    found = []
    for part in parts:
        layout = part.spec.layout
        slot = part.slot
        number = part.number
        if layout.mode in ("spread", "step", "step_centred"):
            found.append(Parameter(f"p{number}_count", "count", layout.count, 1, MAX_COUNT, (Target(slot, "count"),)))
        if layout.mode in ("step", "step_centred"):
            found.append(Parameter(f"p{number}_step", "length", layout.step, min(1.0, layout.step), MAX_STEP,
                                   (Target(slot, "step"),)))
        if layout.mode in ("face", "step", "distances"):
            found.append(Parameter(f"p{number}_start_gap", "length", layout.start.gap, -MAX_GAP, MAX_GAP,
                                   (Target(slot, "start_gap"),)))
    return found


def _ranged(parameter: Parameter, wanted: dict[str, Any] | None) -> Parameter:
    if not wanted:
        return parameter
    low = wanted.get("min", parameter.low)
    high = wanted.get("max", parameter.high)
    label = wanted.get("label", parameter.label) or ""
    return Parameter(parameter.key, parameter.kind, parameter.default, low, high, parameter.targets, label)


def _box_of(scene: Any, outside: list[Outside], originals: list[dict[str, Any]], frame: Frame | None = None):
    """(face text → box face, box size (w, h, d), box placement) for faces outside the template, or the reason; the
    box stands in ``frame`` (default: the frame of the first wall among the faces, else of the first face)."""
    resolved = []
    for item in outside:
        if item.face.is_plane:
            from mobilya.domain.bound.scene import plane_box
            box, side = plane_box(item.face)
        else:
            found = scene.resolve(item.face)
            if isinstance(found, str):
                return found
            box, side = found.box, found.side
        resolved.append((item, box, side))
    walls = [r for r in resolved if r[1].group == "wall"]
    frame = frame or (walls or resolved)[0][1].frame
    host = Host("", "", frame, tuple(Lin.constant(v) for v in frame.origin), None)
    planes: dict[tuple[int, int], float] = {}
    faces = {}
    for item, box, side in resolved:
        try:
            plane = plane_in(host, box, side)
        except NotParallel:
            return tr("{face} is not square to the others: the faces around a box of faces must be at right "
                      "angles.", face=item.label)
        key = (plane.axis, plane.sign)
        coord = plane.coordinate.value
        if key in planes and abs(planes[key] - coord) > SAME:
            return tr("Two faces looking the same way stand at different places ({face}): they cannot be one "
                      "face of a box.", face=item.label)
        planes[key] = coord
        faces[item.face.text()] = FaceRef(BOX, BOX_ROLE, ("-" if plane.sign > 0 else "+") + AXES[plane.axis])
    # the boards in that frame give the sides no face names
    low = [None, None, None]
    high = [None, None, None]
    for original in originals:
        part_frame = Frame.from_json(original.get("frame"))
        for copy in original.get("copies", ()):
            position = [float(v) for v in copy["position_mm"]]
            size = [float(v) for v in copy["size_mm"]]
            corners = [part_frame.world((x, y, z)) for x in (position[0], position[0] + size[0])
                       for y in (position[1], position[1] + size[1]) for z in (position[2], position[2] + size[2])]
            local = [frame.local(c) for c in corners]
            for axis in range(3):
                values = [p[axis] for p in local]
                low[axis] = min(values) if low[axis] is None else min(low[axis], min(values))
                high[axis] = max(values) if high[axis] is None else max(high[axis], max(values))
    for axis in range(3):
        if (axis, 1) in planes:
            low[axis] = planes[(axis, 1)]
        if (axis, -1) in planes:
            high[axis] = planes[(axis, -1)]
        if low[axis] is None or high[axis] is None or high[axis] - low[axis] < model.BOX_RANGE[0]:
            return tr("The faces outside leave no box of at least {size} mm.", size=f"{model.BOX_RANGE[0]:g}")
    size = (high[0] - low[0], high[2] - low[2], high[1] - low[1])
    if max(size) > model.BOX_RANGE[1]:
        return tr("A box of faces is {low}–{high} mm in each direction.", low=f"{model.BOX_RANGE[0]:g}",
                  high=f"{model.BOX_RANGE[1]:g}")
    x, y, z = frame.world((low[0], low[1], low[2]))
    placement = {"x": _r(x), "y": _r(y), "z": _r(z), "rotation": _r(frame.angle % 360.0)}
    return faces, tuple(_r(v) for v in size), placement


def _compare(rebuilt: "Built", originals: dict[str, dict[str, Any]], numbers: dict[str, int],
             converted: set[tuple[int, str]]) -> tuple[list[str], list[str]]:
    """Differences between the rebuilt boards and joints and the original ones."""
    from mobilya.services import bound as bound_service
    differences: list[str] = []
    notes: list[str] = []
    for name, original in originals.items():
        slot = f"P{numbers[name]}"
        solution = rebuilt.solutions.get(rebuilt.names[slot])
        label = original.get("label", name)
        if solution is None or not solution.ok:
            reason = solution.problems[0] if solution is not None and solution.problems else ""
            differences.append(tr("{part} cannot be built: {reason}", part=label, reason=reason))
            continue
        copies = {_copy_index(c["role"]): c for c in original.get("copies", ())}
        if len(copies) != len(solution.copies):
            differences.append(tr("{part}: {new} copies instead of {old}", part=label, new=len(solution.copies),
                                  old=len(copies)))
            continue
        old_frame = Frame.from_json(original.get("frame"))
        for copy in solution.copies:
            before = copies.get(copy.index)
            if before is None:
                differences.append(tr("{part}: {new} copies instead of {old}", part=label, new=len(solution.copies),
                                      old=len(copies)))
                break
            position = [float(v) for v in before["position_mm"]]
            size = [float(v) for v in before["size_mm"]]
            old = _world_box(old_frame, position, [p + s for p, s in zip(position, size)])
            new = _world_box(solution.host.frame, copy.position, [p + s for p, s in zip(copy.position, copy.size)])
            if any(abs(a - b) > SAME for a, b in zip(old[0] + old[1], new[0] + new[1])):
                differences.append(tr("{part} ({index}) would stand elsewhere or have another size",
                                      part=label, index=copy.index))
                break
            board_old = bound_service.board_of(original, before)
            board_new = solution.board(copy)
            if board_old.bands() != board_new.bands() or board_old.band_counts() != board_new.band_counts() \
                    or board_old.grain() != board_new.grain():
                differences.append(tr("{part}: the edge bands or the grain would change", part=label))
                break
        joints = (original.get("joints") or {}).get("faces") or []
        if rebuilt.plan is None and not joints:
            continue
        now = {(_copy_index(f.copy), f.face): f for f in (rebuilt.plan.face_list(rebuilt.names[slot])
                                                          if rebuilt.plan is not None else [])}
        for face in joints:
            key = (_copy_index(face.get("copy", "")), face.get("face", ""))
            found = now.get(key)
            if found is not None and (numbers[name], found.slot) in converted:
                if face.get("state") == "made" and (found is None or found.state != "made"):
                    notes.append(tr("{part} ▸ {face}: against the box of faces it gets no {rule}.", part=label,
                                    face=face.get("name", key[1]), rule=face.get("rule", "")))
                continue
            ruled = face.get("state") in ("made", "refused", "unused")      # a free face gets nothing anyway
            if found is None or found.state != face.get("state") or found.holes != face.get("holes", 0) \
                    or (ruled and (found.kind or "none") != face.get("rule")):
                differences.append(tr("{part} ▸ {face}: the joint would come out otherwise", part=label,
                                      face=face.get("name", key[1])))
                break
    return differences, notes


# ---------------------------------------------------------------------------------------------- making it again
@dataclass
class Built:
    """A template made again in a planned project: the instance, the placed objects, the bound parts solved."""
    instance: Instance
    project: dict[str, Any]
    names: dict[str, str]                        # slot -> planned object name
    numbers: dict[str, int]                      # part slot -> production number
    cabinets: list[dict[str, Any]]               # slot, label, spec, placement (in the room)
    box: dict[str, Any] | None
    specs: dict[str, BoundPart]                  # planned name -> specification with the planned names
    solutions: dict[str, Any]
    plan: Any = None                             # the joints (None: no joint rules anywhere)
    warnings: list[str] = field(default_factory=list)


def build(template: OwnTemplate, values: dict[str, Any] | None, project: dict[str, Any] | None,
          placement: dict[str, float], box_placement: dict[str, float] | None = None, next_number: int = 0,
          labels: dict[str, str] | None = None) -> Built:
    """The template made with ``values`` in ``project`` (the main cabinet, or the box of faces, at ``placement``):
    every bound part solved and every joint planned; refused (ValueError) with the reason before anything is built."""
    from mobilya.services.bound_joints import plan_project, solved
    from mobilya.domain.bound.joints import refusal
    instance = model.instantiate(template, values)
    base = json.loads(json.dumps(project or {}, default=str))
    base.setdefault("cabinets", [])
    base.setdefault("bound", [])
    labels = labels or {}
    names: dict[str, str] = {}
    cabinets = []
    planned = dict(base)
    planned["cabinets"] = list(base["cabinets"])
    for slot, label, spec, relative_place in instance.cabinets:
        name = f"{PREFIX}{slot}"
        place = dict(placement) if slot == "C1" else compose(placement, relative_place)
        if slot == "C1":
            place.setdefault("z", relative_place.get("z", 0.0))
        place = {k: float(place.get(k, 0.0)) for k in ("x", "y", "z", "rotation")}
        label = labels.get(slot, label)
        names[slot] = name
        cabinets.append({"slot": slot, "label": label, "spec": spec, "placement": place})
        planned["cabinets"].append(cabinet_model(name, label, spec, place))
    box = None
    if instance.box is not None:
        name = f"{PREFIX}{BOX}"
        names[BOX] = name
        place = {k: float((box_placement or placement).get(k, 0.0)) for k in ("x", "y", "z", "rotation")}
        label = labels.get(BOX, template.box.label or tr("Box of faces"))
        mode = template.box.mode
        box = {"label": label, "size": list(instance.box), "placement": place, "mode": mode}
        planned["face_boxes"] = list(base.get("face_boxes", []) or []) + [box_model(name, label, instance.box, place,
                                                                                    mode)]
    following = next_number or (max([int(m.get("number") or 0) for m in _parts(base)], default=0) + 1)
    numbers = {}
    for index, (slot, _) in enumerate(instance.parts):
        names[slot] = f"{PREFIX}{slot}"
        numbers[slot] = following + index
    specs = {}
    for slot, _ in instance.parts:
        spec = model.bind(instance, slot, names, numbers)
        specs[names[slot]] = spec
    _, solutions_list, solutions = solved(planned, specs)
    warnings = []
    for slot, _ in instance.parts:
        solution = solutions[names[slot]]
        if not solution.ok:
            label = specs[names[slot]].label or slot
            raise ValueError(tr("{part}: {reason}", part=label, reason=solution.problems[0] if solution.problems
                                else tr("it cannot be built")))
        if solution.orphans:
            raise ValueError(tr("{part}: {reason}", part=specs[names[slot]].label or slot,
                                reason=solution.orphans[0][1]))
        warnings.extend(solution.warnings)
    plan = None
    if any(spec.joints is not None for spec in specs.values()) or any(
            (m.get("spec") or {}).get("joints") for m in _parts(base)):
        before = plan_project(base) if any((m.get("spec") or {}).get("joints") for m in _parts(base)) else None
        plan = plan_project(planned, specs)
        for name in specs:
            problem = refusal(None, plan, name)
            if problem:
                raise ValueError(problem)
        problem = refusal(before, plan, "")
        if problem:
            raise ValueError(problem)
    return Built(instance, planned, names, numbers, cabinets, box, specs, solutions, plan, warnings)


def default_box_placement(project: dict[str, Any] | None, gap: float = 200.0) -> dict[str, float]:
    """A new box of faces beside everything in the project (on the floor, to the right)."""
    right = None
    for item in (project or {}).get("cabinets", []) or []:
        frame = Frame.of_placement(item.get("placement"))
        for part in item.get("parts", ()):
            if part.get("position_mm") is None:
                continue
            p, s = part["position_mm"], part["size_mm"]
            box = _world_box(frame, p, [a + b for a, b in zip(p, s)])
            right = box[1][0] if right is None else max(right, box[1][0])
    for item in _parts(project):
        frame = Frame.from_json(item.get("frame"))
        for copy in item.get("copies", ()):
            p, s = copy["position_mm"], copy["size_mm"]
            box = _world_box(frame, p, [a + b for a, b in zip(p, s)])
            right = box[1][0] if right is None else max(right, box[1][0])
    for item in (project or {}).get("face_boxes", []) or []:
        frame = Frame.of_placement(item.get("placement"))
        w, h, d = item["size"]
        box = _world_box(frame, (0, 0, 0), (w, d, h))
        right = box[1][0] if right is None else max(right, box[1][0])
    return {"x": 0.0 if right is None else _r(right + gap), "y": 0.0, "z": 0.0, "rotation": 0.0}


# ---------------------------------------------------------------------------------------------- what is shown
def boards_of(built: Built) -> list[tuple[str, tuple, tuple]]:
    """(kind, world low, world high) of every board of a built template, and the box of faces."""
    found = []
    for cabinet in built.cabinets:
        frame = Frame.of_placement(cabinet["placement"])
        for part in cabinet["spec"].parts():
            kind = part.group if part.group in ("carcass", "back", "shelf", "front") else "other"
            low, high = _world_box(frame, part.position, [p + s for p, s in zip(part.position, part.size)])
            found.append((kind, low, high))
    if built.box is not None:
        frame = Frame.of_placement(built.box["placement"])
        w, h, d = built.box["size"]
        low, high = _world_box(frame, (0, 0, 0), (w, d, h))
        found.append(("box", low, high))
    for name in built.specs:
        solution = built.solutions[name]
        for copy in solution.copies:
            low, high = _world_box(solution.host.frame, copy.position,
                                   [p + s for p, s in zip(copy.position, copy.size)])
            found.append(("bound", low, high))
    return found


def outline(built: Built) -> dict[str, Any]:
    """The picture of the template: every board seen from the front of the main cabinet (or the box), in mm."""
    if built.cabinets:
        frame = Frame.of_placement(built.cabinets[0]["placement"])
    else:
        frame = Frame.of_placement(built.box["placement"])
    rectangles = []
    for kind, low, high in boards_of(built):
        corners = [frame.local((x, y, z)) for x in (low[0], high[0]) for y in (low[1], high[1])
                   for z in (low[2], high[2])]
        xs = [c[0] for c in corners]
        zs = [c[2] for c in corners]
        rectangles.append((kind, min(xs), min(zs), max(xs) - min(xs), max(zs) - min(zs)))
    if not rectangles:
        return {}
    left = min(r[1] for r in rectangles)
    bottom = min(r[2] for r in rectangles)
    right = max(r[1] + r[3] for r in rectangles)
    top = max(r[2] + r[4] for r in rectangles)
    order_of = {"box": 0, "back": 1, "carcass": 2, "shelf": 3, "other": 3, "bound": 4, "front": 5}
    rectangles.sort(key=lambda r: order_of.get(r[0], 3))
    return {"size": [round(right - left, 1), round(top - bottom, 1)],
            "boards": [[round(x - left, 1), round(z - bottom, 1), round(w, 1), round(h, 1), kind]
                       for kind, x, z, w, h in rectangles][:400]}


def summary(built: Built) -> str:
    """"Cabinet 1000 × 2000 × 600 mm · 2 bound parts (4 boards)" in the interface language."""
    from mobilya import units
    template = built.instance.template
    width, height, depth = (built.instance.values[k] for k in model.SIZE_KEYS)
    size = tr("{width} × {height} × {depth} mm", width=units.size(width), height=units.size(height),
              depth=units.size(depth))
    boards = sum(len(built.solutions[n].copies) for n in built.specs)
    bits = [tr("Cabinet {size}", size=size) if template.host == "cabinet" else tr("Box of faces {size}", size=size)]
    if len(built.cabinets) > 1:
        bits.append(tr("{count} cabinets", count=len(built.cabinets)))
    if built.specs:
        bits.append(tr("{count} bound parts ({boards} boards)", count=len(built.specs), boards=boards))
    return " · ".join(bits)


def describe(built: Built, unit_code: str = "") -> dict[str, Any]:
    """A built template as the commands and the panel show it (a dry run)."""
    from mobilya.services.bound import describe_solution
    from mobilya.domain.production import production_id
    parts = []
    for slot, spec in built.instance.parts:
        name = built.names[slot]
        solution = built.solutions[name]
        unit = f"B{built.numbers[slot]}"
        data = describe_solution(solution, production_id(unit_code, unit, "") if unit_code else "")
        data.update({"slot": slot, "label": built.specs[name].label, "role": built.specs[name].role})
        if built.plan is not None:
            data["joints"] = [face.to_json() for face in built.plan.face_list(name)]
            data["holes"] = sum(face.holes for face in built.plan.face_list(name))
        parts.append(data)
    return {"text": summary(built), "values": dict(built.instance.values), "warnings": list(built.warnings),
            "cabinets": [{"slot": c["slot"], "label": c["label"], "placement": c["placement"],
                          "size": [c["spec"].width, c["spec"].height, c["spec"].depth],
                          "parts": len(c["spec"].parts())} for c in built.cabinets],
            "box": dict(built.box) if built.box is not None else None, "parts": parts}


def creation(built: Built) -> dict[str, Any]:
    """What the CAD layer builds (``cad.own_templates.create``): the cabinets with their places in the room, the box
    of faces, the bound parts with the template's slot faces (bound to the real objects inside the transaction)."""
    return {"template": built.instance.template.name,
            "cabinets": [{"slot": c["slot"], "label": c["label"], "spec": asdict(c["spec"]),
                          "placement": c["placement"]} for c in built.cabinets],
            "box": dict(built.box) if built.box is not None else None,
            "parts": [{"slot": slot, "label": spec.label, "spec": spec.to_json()}
                      for slot, spec in built.instance.parts]}


def template_row(template: OwnTemplate) -> dict[str, Any]:
    """A template as the lists show it."""
    labels = template.part_labels()
    return {"key": template.key, "name": template.name, "description": template.description,
            "category": template.category, "category_name": template.category_name, "host": template.host,
            "size": list(template.size), "bound_parts": len(template.parts), "cabinets": len(template.cabinets),
            "parameters": [{"key": p.key, "label": p.title(labels), "kind": p.kind, "default": p.default,
                            "min": p.low, "max": p.high, "targets": [t.text() for t in p.targets]}
                           for p in template.parameters],
            "preview": template.preview, "created": template.created, "made_from": template.made_from}


def check_template(template: OwnTemplate) -> None:
    """Refuse (ValueError) a template that cannot be made at its own sizes (a file from elsewhere, a hand edit)."""
    place = {"x": 0.0, "y": 0.0, "z": template.cabinets[0].placement.get("z", 0.0) if template.cabinets else 0.0,
             "rotation": 0.0}
    try:
        build(template, {}, {}, place)
    except ValueError as exc:
        raise ValueError(tr("Own template '{name}' cannot be made: {reason}", name=template.name,
                            reason=str(exc))) from exc


# ---------------------------------------------------------------------------------------------- the library
def library_path(data_dir: Path) -> Path:
    return Path(data_dir) / FILE_NAME


def own(data_dir: Path) -> list[OwnTemplate]:
    """The workshop's templates (an unreadable file is reported, never replaced silently)."""
    path = library_path(data_dir)
    if not path.is_file():
        return []
    try:
        return model.read_library(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The own template file could not be read: {path} ({problem})", path=str(path),
                                problem=str(exc))) from exc


def _write(data_dir: Path, templates: Iterable[OwnTemplate]) -> None:
    """Atomically, the previous file kept as ``own_templates.json.bak``."""
    path = library_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(model.library_data(templates), ensure_ascii=False, indent=1) + "\n"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    if path.is_file():
        backup = path.with_name(path.name + ".bak")
        backup.write_bytes(path.read_bytes())
    temporary.replace(path)


def save(data_dir: Path, template: OwnTemplate, replace_existing: bool = False) -> str:
    """Add a template; one with the same key (or name) and other content only with ``replace_existing``.
    Returns "added", "replaced" or "unchanged"."""
    templates = own(data_dir)
    current = model.find(templates, template.key)
    if current is not None and _same(current, template):
        return "unchanged"
    named = next((t for t in templates if t.name.casefold() == template.name.casefold() and t.key != template.key),
                 None)
    if (current is not None or named is not None) and not replace_existing:
        raise FurnitureError(tr("An own template '{name}' already exists; nothing was replaced.",
                                name=(current or named).name))
    kept = [t for t in templates if t.key != template.key and (named is None or t.key != named.key)]
    position = next((i for i, t in enumerate(templates) if t.key in (template.key, getattr(named, "key", None))),
                    len(templates))
    kept.insert(min(position, len(kept)), template)
    _write(data_dir, kept)
    return "replaced" if current is not None or named is not None else "added"


def _same(a: OwnTemplate, b: OwnTemplate) -> bool:
    return replace(a, created="") == replace(b, created="")


def get(data_dir: Path, key: str) -> OwnTemplate:
    found = model.find(own(data_dir), key)
    if found is None:
        raise FurnitureError(tr("Own template not found: {key}", key=key))
    return found


def delete(data_dir: Path, key: str) -> OwnTemplate:
    templates = own(data_dir)
    found = model.find(templates, key)
    if found is None:
        raise FurnitureError(tr("Own template not found: {key}", key=key))
    _write(data_dir, [t for t in templates if t.key != key])
    return found


def rename(data_dir: Path, key: str, name: str | None = None, category: str | None = None,
           description: str | None = None) -> OwnTemplate:
    templates = own(data_dir)
    found = model.find(templates, key)
    if found is None:
        raise FurnitureError(tr("Own template not found: {key}", key=key))
    if name is not None and any(t.name.casefold() == name.strip().casefold() and t.key != key for t in templates):
        raise FurnitureError(tr("An own template '{name}' already exists; nothing was replaced.", name=name.strip()))
    changed = replace(found, name=found.name if name is None else name,
                      category=found.category if category is None else category,
                      description=found.description if description is None else description)
    _write(data_dir, [changed if t.key == key else t for t in templates])
    return changed


def duplicate(data_dir: Path, key: str, name: str | None = None) -> OwnTemplate:
    templates = own(data_dir)
    found = model.find(templates, key)
    if found is None:
        raise FurnitureError(tr("Own template not found: {key}", key=key))
    names = [t.name for t in templates]
    wanted = (name or "").strip() or model.unique_name(tr("{name} (copy)", name=found.name), names)
    if any(n.casefold() == wanted.casefold() for n in names):
        raise FurnitureError(tr("An own template '{name}' already exists; nothing was replaced.", name=wanted))
    copy = replace(found, key=model.unique_key(found.key, [t.key for t in templates]), name=wanted,
                   created=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
    _write(data_dir, templates + [copy])
    return copy


def read_file(source: Path) -> list[OwnTemplate]:
    try:
        data = json.loads(Path(source).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The own template file could not be read: {path} ({problem})", path=str(source),
                                problem=str(exc))) from exc
    try:
        templates = model.read_library(data)
        for template in templates:
            check_template(template)
    except ValueError as exc:
        raise FurnitureError(str(exc)) from exc
    return templates


def import_file(data_dir: Path, source: Path, replace_existing: bool = False, copies: bool = False,
                dry_run: bool = False) -> model.ImportResult:
    incoming = read_file(source)
    result = model.import_templates(own(data_dir), incoming, replace_existing, copies)
    if not dry_run and (result.added or result.replaced or result.copied):
        _write(data_dir, result.templates)
    return result


def write_file(target: Path, templates: Iterable[OwnTemplate], name: str = "") -> str:
    """A template file to share (created exclusively: an existing file is never overwritten)."""
    try:
        with Path(target).open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(model.library_data(templates, name), stream, ensure_ascii=False, indent=1)
            stream.write("\n")
    except FileExistsError as exc:
        raise FurnitureError(tr("The file already exists; nothing was overwritten.")) from exc
    return str(target)


__all__ = ["Built", "Capture", "build", "capture", "check_template", "creation", "default_box_placement", "delete",
           "describe", "duplicate", "get", "import_file", "own", "outline", "read_file", "rename", "save",
           "summary", "template_row", "write_file"]
