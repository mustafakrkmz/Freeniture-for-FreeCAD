"""Bound parts in the outputs (stage BP1), and the workshop's panel models. Pure Python: no FreeCAD, no Qt.

The FreeCAD model is read like the cabinets' (``inspect_project`` → ``project["bound"]``: every bound part with its
specification, its state and the real sizes of its copies). From there:

- ``rows``: one cut-list row per copy (production ID ``<project>-B<n>-<copy>``, saw sizes, edge bands per edge,
  grain), so the cut list, edge-banding list, sheet plan and nesting, cost and quote, labels and the report take
  them like every other board;
- ``face_jobs``: one CNC face job per copy, the reference face with the board's outline (a copy drilled on a large
  face by the joints of stage BP3 is left to its drilled entry, ``services.bound_joints.drilled``);
- ``export_data`` / ``imported``: the project JSON's ``bound_parts`` (faces named by the production units, so a
  project rebuilt in another document binds to the same parts);
- ``describe``: what the panel and the commands show (sizes, state, orphans with their reasons, faces);
- stage BP4: a board between faces at an angle (``shaped_of``) keeps its rectangle on the cut list with the note
  "cut: trapezoid", its true outline in the CNC programs, the labels and the sheet plan, its edge bands along the
  true edges, and how it is cut in the notes (``shape_notes``);
- the panel model library: the catalogue's models plus the workshop's own (``panel_models.json`` in the user data
  folder, written atomically, nothing replaced silently).
"""
from dataclasses import replace
import json
from pathlib import Path
from typing import Any, Iterable

from mobilya.domain.material_names import current as named, shown
from mobilya.domain.bound import panel_models
from mobilya.domain.bound.board import EDGE_NAMES, Board
from mobilya.domain.bound.panel_models import PanelModel
from mobilya.domain.bound.solver import Solution
from mobilya.domain.bound.spec import BoundPart
from mobilya.domain.production import bound_codes, bound_part_code, fixed_numbers, production_id
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

FILE_NAME = "panel_models.json"
ROOM_UNIT = "room"
STATE_NAMES = {"ok": "bound", "orphan": "orphan: a face is gone, the last size is kept", "error": "cannot be built"}


def parts(project: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The bound parts of an inspected project (none in older projects)."""
    return [model for model in (project or {}).get("bound", []) or [] if "error" not in model]


def root_host(models: Iterable[dict[str, Any]], model: dict[str, Any]) -> str:
    """The object a bound part is placed in at the end of its chain (November 2026): a shelf bound to a bound
    partition inside a cabinet is placed in that cabinet too (its lists, its drawings), not only in the partition."""
    by_name = {m.get("name", ""): m for m in models}
    host, seen = str(model.get("host", "") or ""), {model.get("name", "")}
    while host in by_name and host not in seen:
        seen.add(host)
        host = str(by_name[host].get("host", "") or "")
    return host


def dependents(project: dict[str, Any] | None, name: str) -> list[dict[str, Any]]:
    """The bound parts that follow an object (a reference volume, a cabinet, a bound part): bound to its faces, or to
    the faces of a part that follows it, in dependency order (reference volume → sides → shelf → …)."""
    models = parts(project)
    found: list[dict[str, Any]] = []
    names = {name}
    grew = True
    while grew:
        grew = False
        for model in models:
            if model in found:
                continue
            try:
                used = spec_of(model).objects()
            except (KeyError, TypeError, ValueError):
                continue
            if used & names:
                found.append(model)
                names.add(model.get("name", ""))
                grew = True
    return found


def relations(project: dict[str, Any] | None, name: str) -> list[dict[str, Any]]:
    """What follows an object, face by face: for each bound part (in dependency order) every face it is bound to, its
    readable name, the gap from it and whether it is found now (an orphan keeps its last place and is reported)."""
    from mobilya.domain.bound.pick import SLOT_WORDS
    from mobilya.domain.bound.scene import face_label, scene_of
    scene = scene_of(project or {})
    rows = []
    for model in dependents(project, name):
        spec = spec_of(model)
        orphans = list(model.get("orphans", []) or [])
        for slot, face in spec.references():
            box = scene.boxes.get((face.object, face.role))
            text = face_label(scene, box, face.side) if box is not None else face.text()
            found = box is not None and not any(o.startswith(f"{slot}:") for o in orphans)     # "slot: reason"
            rows.append({"part": model.get("name", ""), "label": model.get("label", model.get("name", "")),
                         "slot": slot, "slot_text": tr(SLOT_WORDS.get(slot, slot)), "face": face.text(),
                         "face_text": text, "direct": face.object == name, "found": found,
                         "state": model.get("state", "ok")})
    return rows


def unit_ids(models: Iterable[dict[str, Any]], project_code: str) -> dict[str, str]:
    """``{bound part name: "M1-B2"}``."""
    models = list(models)
    codes = bound_codes([m.get("name", "") for m in models], fixed_numbers(models))
    return {name: production_id(project_code, code, "") for name, code in codes.items()}


def spec_of(model: dict[str, Any]) -> BoundPart:
    return BoundPart.from_json(model["spec"])


def board_of(model: dict[str, Any], copy: dict[str, Any]) -> Board:
    """A copy's board from the model (its real sizes) and the solver's axes and faces."""
    spec = spec_of(model)
    axes = {key: int(value) for key, value in (model.get("axes") or {}).items()}
    faces = {key: (int(value[0]), int(value[1])) for key, value in (model.get("faces") or {}).items()}
    size = tuple(float(v) for v in copy["size_mm"])
    if not axes:            # never solved (an error from the start): the thinnest direction is the thickness
        order = sorted(range(3), key=lambda i: size[i])
        axes = {"t": order[0], "a": order[2], "b": order[1]}
    if not faces:
        return Board(spec, axes, faces, size)
    from mobilya.domain.bound.board import against_faces, good_face
    from mobilya.domain.bound.geometry import Frame
    from mobilya.domain.bound.solver import Memory
    memory = Memory.from_json(model.get("memory"))
    frame = Frame.from_json(model["frame"]) if model.get("frame") else memory.frame
    low = tuple(float(v) for v in copy.get("position_mm") or (0.0, 0.0, 0.0))
    high = tuple(low[i] + size[i] for i in range(3))
    against = against_faces(spec, faces, memory.planes, low, high)
    return Board(spec, axes, faces, size, against, good_face(spec, faces, against, frame, low, high))


def shaped_of(model: dict[str, Any], copy: dict[str, Any]) -> Any:
    """Stage BP4: a copy cut to a shape (``domain.bound.shaped.ShapedBoard``), or None for a rectangle."""
    if not copy.get("outline"):
        return None
    from mobilya.domain.bound.shaped import of
    return of(board_of(model, copy), copy["outline"])


def _points(points: Iterable[tuple[float, float]]) -> tuple:
    return tuple((round(u, 3) + 0.0, round(v, 3) + 0.0) for u, v in points)


def copy_name(model: dict[str, Any], role: str) -> str:
    """The name of a copy in the lists: the bound part's name, numbered when it has several copies."""
    from mobilya.domain.production import bound_part_code
    label = str(model.get("label", "") or model.get("name", "")).replace(" ✎", "").strip() or tr("Bound part")
    if len(model.get("copies", ())) <= 1:
        return label
    return f"{label} ({int(bound_part_code(role))})" if bound_part_code(role).isdigit() else label


def host_label(model: dict[str, Any]) -> str:
    labels = model.get("labels") or {}
    start = labels.get("start", "")
    return start.split(" ▸ ")[0] if " ▸ " in start else ""


def rows(models: Iterable[dict[str, Any]], project_code: str = "", host: str | None = None,
         skip_hosts: Iterable[str] = ()) -> list:
    """One cut-list row per copy of every bound part (with the number of its holes, stage BP3); with ``host`` only
    the bound parts placed in that cabinet (the selected cabinet's list), without those placed in ``skip_hosts``;
    numbered as in the whole project."""
    skip_hosts = set(skip_hosts)
    from mobilya.services.bound_joints import hole_count
    from mobilya.services.cutlist import CutlistRow
    models = [m for m in models if "error" not in m]
    units = unit_ids(models, project_code) if project_code else {}
    result = []
    for model in models:
        placed = root_host(models, model)
        if host is not None and placed != host or placed in skip_hosts:
            continue
        unit = units.get(model.get("name", ""), "")
        where = host_label(model)
        for copy in model.get("copies", ()):
            if not copy.get("valid", True) or copy.get("solid_count", 1) != 1:
                raise FurnitureError(tr("The cut list needs valid single-solid panels."))
            board = board_of(model, copy)
            band_length, band_width = board.band_counts()
            name = copy_name(model, copy["role"])
            shaped = shaped_of(model, copy)
            extra: dict[str, Any] = slot_fields(model, copy["role"], board)
            if shaped is not None:              # stage BP4: cut from the rectangle, the note says to what
                name = f"{name} ({shaped.cut_word()})"
                extra |= {"shape": shaped.kind, "outline": _points(shaped.outline()),
                         "outline_bands": tuple(shaped.band_flags()),
                         "band_mm": round(shaped.band_mm(), 3) if board.band_thickness else 0.0}
            result.append(CutlistRow(name, 1, board.length, board.width,
                                     board.thickness, named(copy.get("material") or board.spec.panel.material), where,
                                     band_length, band_width, board.grain(), board.band_thickness, copy["role"],
                                     "bound", hole_count(model, copy["role"]),
                                     production_id("", unit, bound_part_code(copy["role"])) if unit else "",
                                     **extra))
    return result


def slot_fields(model: dict[str, Any], role: str, board: Any = None) -> dict[str, Any]:
    """The slots of a copy's interlocking joints and their dog-bones on its face, in (length, width) (cut-list row)."""
    from mobilya.services.bound_joints import copy_grooves, copy_holes
    slots = [g for g in copy_grooves(model, role) if g.through]
    if not slots:
        return {}
    board = board or board_of(model, next(c for c in model["copies"] if c["role"] == role))
    u, v = board.axes[board.length_direction], board.axes[board.width_direction]
    return {"slots": tuple(_points([(g.low[u], g.low[v]), (g.high[u], g.high[v])])[0]
                           + _points([(g.high[u], g.high[v])])[0] for g in slots),
            "reliefs": tuple(_points([(h.origin[u], h.origin[v])])[0] + (h.diameter,)
                             for h in copy_holes(model, role) if h.purpose == "dog_bone")}


def slot_notes(model: dict[str, Any], role: str) -> list[str]:
    """How a copy's interlocking joints are cut: every kind of slot with its size, the dog-bones, the cutter."""
    from collections import Counter
    from mobilya import units
    from mobilya.services.bound_joints import copy_grooves, copy_holes
    slots = [g for g in copy_grooves(model, role) if g.through]
    if not slots:
        return []
    found = Counter((g.name, g.width, g.length) for g in slots)
    notes = [tr("{count} × {slot} {width} × {length} mm through", count=count, slot=name.lower(),
                width=f"{width:g}", length=f"{length:g}") for (name, width, length), count in found.items()]
    bones = [h.diameter for h in copy_holes(model, role) if h.purpose == "dog_bone"]
    if bones:
        notes.append(tr("{count} dog-bones Ø{diameter} at the inner corners", count=len(bones),
                        diameter=f"{max(bones):g}"))
    board = board_of(model, next(c for c in model["copies"] if c["role"] == role))
    notes.append(tr("cut on the CNC router from the {length} × {width} mm rectangle, with no larger cutter than "
                    "Ø{cutter}", length=units.size(board.length), width=units.size(board.width),
                    cutter=f"{min(g.cutter for g in slots):g}"))
    return notes


def shape_notes(models: Iterable[dict[str, Any]], project_code: str = "") -> list[str]:
    """Stage BP4: how every shaped board is cut (one line per board; copies cut alike share it); and the slots of the
    interlocking joints."""
    models = [m for m in models if "error" not in m]
    units = unit_ids(models, project_code) if project_code else {}
    lines: list[str] = []
    for model in models:
        unit = units.get(model.get("name", ""), "")
        words = _face_words(model)
        for copy in model.get("copies", ()):
            shaped = shaped_of(model, copy)
            notes = (shaped.notes(words) if shaped is not None else []) + slot_notes(model, copy["role"])
            if not notes:
                continue
            ident = production_id("", unit, bound_part_code(copy["role"])) if unit else copy["role"]
            line = f"{copy_name(model, copy['role'])} ({ident}): " + "; ".join(notes) + "."
            if line not in lines:
                lines.append(line)
    return lines


def _face_words(model: dict[str, Any]) -> dict[str, str]:
    """The faces of a bound part's board in words ("top edge (b2)") for the notes."""
    from mobilya.domain.bound.joints import END_WORDS
    from mobilya.domain.bound.scene import EDGE_WORDS
    from mobilya.domain.bound.geometry import side_of
    faces = model.get("faces") or {}
    copies = model.get("copies") or ()
    if not faces or not copies:
        return {}
    board = board_of(model, copies[0])
    words = {}
    for face, (axis, sign) in faces.items():
        if face in ("t1", "t2"):
            continue
        side = side_of(int(axis), int(sign))
        word = END_WORDS[side] if face[0] == board.length_direction else EDGE_WORDS[side]
        words[face] = f"{tr(word)} ({face})"
    return words


def face_jobs(models: Iterable[dict[str, Any]], project_code: str = "", canvas: str | None = None) -> list:
    """The reference face of every copy with its outline at the saw size; a copy whose joints drill a large face is
    left out (its drilled faces come with the drilled entries of ``services.bound_joints.drilled``). With ``canvas``
    only that canvas's boards, numbered as in the whole project."""
    from mobilya.services.bound_joints import large_face_work
    from mobilya.services.drilling_export import ascii_name
    from mobilya.services.machining import FaceJob
    models = [m for m in models if "error" not in m]
    units = unit_ids(models, project_code) if project_code else {}
    jobs = []
    for model in models:
        if canvas is not None and model.get("canvas") != canvas:
            continue
        unit = units.get(model.get("name", ""), "")
        for copy in model.get("copies", ()):
            if large_face_work(model, copy["role"]):
                continue
            board = board_of(model, copy)
            part_id = production_id("", unit, bound_part_code(copy["role"])) if unit else ""
            name = copy_name(model, copy["role"])
            face = tr("reference face")
            stem = f"{ascii_name(name)}__{ascii_name(face)}"
            stem = f"{part_id}__{stem}" if part_id else f"{copy['role']}__{stem}"
            jobs.append(FaceJob(stem, part_id, f"{name} — {face}", board.length, board.width, board.thickness,
                                named(copy.get("material") or board.spec.panel.material), True, (), (),
                                _band_sides(board),
                                outline=face_outline(model, copy, board)))
    return jobs


def face_outline(model: dict[str, Any], copy: dict[str, Any], board: Board | None = None) -> tuple:
    """Stage BP4: the outline of a shaped copy's reference face, seen from outside (X along the length, never
    mirrored), at the saw size (the banded edges' band taken off); () for a rectangle."""
    from mobilya.domain.bound.shaped import inset
    shaped = shaped_of(model, copy)
    if shaped is None:
        return ()
    board = board or shaped.board
    mirrored = _mirrored(board)
    points = shaped.outline(mirrored)
    band = board.spec.panel.band if board.bands() else 0.0
    distances = [band if banded else 0.0 for banded in shaped.band_flags(mirrored)]
    return _points(inset(points, distances))


def _mirrored(board: Board) -> bool:
    """Whether the reference face, seen from outside with X along the length, has X running against the host axis."""
    if not board.faces:
        return False
    length_axis = board.axes[board.length_direction]
    width_axis = board.axes[board.width_direction]
    normal_axis, normal_sign = board.faces[board.reference_face]
    u = [0.0, 0.0, 0.0]
    v = [0.0, 0.0, 0.0]
    u[length_axis] = 1.0
    v[width_axis] = 1.0
    cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    return cross[normal_axis] * normal_sign < 0


def _band_sides(board: Board) -> tuple[float, float, float, float]:
    """Band thickness on the (left, bottom, right, top) sides of the reference face seen from outside: X along the
    board's length, Y along its width, never mirrored."""
    if not board.faces or not board.bands():
        return (0.0, 0.0, 0.0, 0.0)
    length_axis = board.axes[board.length_direction]
    width_axis = board.axes[board.width_direction]
    normal_axis, normal_sign = board.faces[board.reference_face]
    u = [0.0, 0.0, 0.0]
    v = [0.0, 0.0, 0.0]
    u[length_axis] = 1.0
    v[width_axis] = 1.0
    cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    mirrored = cross[normal_axis] * normal_sign < 0
    by_place = {(axis, sign): name for name, (axis, sign) in board.faces.items()}
    left = by_place.get((length_axis, 1 if mirrored else -1))
    right = by_place.get((length_axis, -1 if mirrored else 1))
    bottom = by_place.get((width_axis, -1))
    top = by_place.get((width_axis, 1))
    bands = set(board.bands())
    band = board.spec.panel.band
    return tuple(band if face in bands else 0.0 for face in (left, bottom, right, top))


# ---------------------------------------------------------------------------------------------- what is shown
def size_text(length: float, width: float, thickness: float) -> str:
    from mobilya import units
    return tr("{length} × {width} × {thickness} mm", length=units.size(length), width=units.size(width),
              thickness=f"{thickness:g}")


def describe_solution(solution: Solution, unit: str = "") -> dict[str, Any]:
    """A solution (a dry run, the panel's preview) as plain data."""
    data: dict[str, Any] = {"state": solution.state, "problems": list(solution.problems),
                            "orphans": [{"slot": slot, "reason": reason} for slot, reason in solution.orphans],
                            "warnings": list(solution.warnings), "faces": dict(solution.labels),
                            "overlaps": [list(o) for o in solution.overlaps],
                            "host": solution.host.label if solution.host else ""}
    if solution.ok and solution.copies:
        board = solution.board()
        data["board"] = {"length": round(board.length, 3), "width": round(board.width, 3),
                         "thickness": round(board.thickness, 3), "material": solution.spec.panel.material,
                         "edges": board.edges(), "bands": list(board.bands()), "grain": board.grain() or "none"}
        shaped = solution_shaped(solution)
        if shaped is not None:                  # stage BP4
            data["board"].update({"shape": shaped.kind, "outline": [list(p) for p in _points(shaped.outline())],
                                  "edge_lengths": shaped.edge_lengths(), "bevels": shaped.bevels(),
                                  "angles": shaped.angles()})
        data["copies"] = [{"role": c.role, "id": production_id("", unit, bound_part_code(c.role)) if unit else "",
                           "size": [round(v, 3) for v in c.size], "position": [round(v, 3) for v in c.position]}
                          for c in solution.copies]
        data["text"] = summary(solution)
    return data


def solution_shaped(solution: Solution, copy: Any = None) -> Any:
    """Stage BP4: the shaped board of a solved copy (default the first), or None for a box."""
    copy = copy or (solution.copies[0] if solution.copies else None)
    if copy is None or not copy.shaped:
        return None
    from mobilya.domain.bound.shaped import ShapedBoard
    return ShapedBoard(solution.board(copy), copy.outline.shape(copy.position))


def summary(solution: Solution) -> str:
    """"764 × 532 × 18 mm · 4 pieces · Suntalam 18 mm" (or the first problem); stage BP4: "trapezoid 1600/1000 ×
    600 × 18 mm …" for a shaped board."""
    if not solution.ok:
        return solution.problems[0] if solution.problems else ""
    if not solution.copies:
        return ""
    board = solution.board()
    shaped = solution_shaped(solution)
    bits = [shaped.text() if shaped is not None else size_text(board.length, board.width, board.thickness)]
    if len(solution.copies) > 1:
        bits.append(tr("{count} pieces", count=len(solution.copies)))
    bits.append(shown(solution.spec.panel.name))
    return " · ".join(bits)


def model_summary(model: dict[str, Any]) -> str:
    copies = model.get("copies", ())
    if not copies:
        return tr(STATE_NAMES["error"])
    board = board_of(model, copies[0])
    shaped = shaped_of(model, copies[0])
    bits = [shaped.text() if shaped is not None else size_text(board.length, board.width, board.thickness)]
    if len(copies) > 1:
        bits.append(tr("{count} pieces", count=len(copies)))
    return " · ".join(bits)


def state_text(model: dict[str, Any]) -> str:
    return tr(STATE_NAMES.get(model.get("state", "ok"), STATE_NAMES["ok"]))


# ---------------------------------------------------------------------------------------------- project JSON
def units_by_name(project: dict[str, Any], project_code: str = "") -> dict[str, str]:
    """``{FreeCAD name: unit}`` of every object a face can name (D1, S1, B2, room)."""
    from mobilya.domain.production import cabinet_codes, piece_codes
    cabinets = list(project.get("cabinets", []))
    solids = [m for m in project.get("solids", []) if "error" not in m]
    found = dict(cabinet_codes([m.get("name", "") for m in cabinets], fixed_numbers(cabinets)))
    found.update(piece_codes([m.get("name", "") for m in solids], fixed_numbers(solids)))
    bound = parts(project)
    found.update(bound_codes([m.get("name", "") for m in bound], fixed_numbers(bound)))
    room = project.get("room") or {}
    if room.get("name"):
        found[room["name"]] = ROOM_UNIT
    for index, box in enumerate(project.get("face_boxes", []) or [], 1):    # stage BP5: boxes of faces
        found[box["name"]] = box_unit(box, index)
    return found


def box_unit(box: dict[str, Any], index: int = 1) -> str:
    """Stage BP5: the unit a box of faces is named by in the project data (``box2``)."""
    return f"box{int(box.get('number') or index)}"


def export_data(project: dict[str, Any], project_code: str) -> list[dict[str, Any]]:
    """The ``bound_parts`` of the project JSON (empty without bound parts)."""
    models = parts(project)
    if not models:
        return []
    names = units_by_name(project, project_code)
    units = unit_ids(models, project_code)
    by_role = {}
    for row in rows(models, project_code):
        by_role[row.role] = row
    from mobilya.services.bound_joints import copy_holes_json
    data = []
    for model in models:
        spec = spec_of(model).with_faces(names)
        copies = []
        for copy in model.get("copies", ()):
            row = by_role.get(copy["role"])
            board = board_of(model, copy)
            flags = board.edge_flags() if board.faces else (False,) * 4
            copies.append({"id": row.part_id if row else "", "role": copy["role"], "name": row.part_name if row else "",
                           "material": row.material if row else "", "length": _n(board.length),
                           "width": _n(board.width), "thickness": _n(board.thickness),
                           "cut_length": _n(row.cut_length) if row else _n(board.length),
                           "cut_width": _n(row.cut_width) if row else _n(board.width),
                           "grain": board.grain() or "none",
                           "edges": {name: _n(board.band_thickness) if on else 0.0
                                     for name, on in zip(EDGE_NAMES, flags)},
                           "size": [_n(v) for v in copy["size_mm"]], "position": [_n(v) for v in copy["position_mm"]],
                           **copy_holes_json(model, copy["role"]), **_shape_json(model, copy)})
        data.append({"id": units.get(model.get("name", ""), ""), "name": model.get("name", ""),
                     "label": model.get("label", ""), "state": model.get("state", "ok"),
                     "frame": {k: _n(v) for k, v in (model.get("frame") or {}).items()},
                     "spec": spec.to_json(), "parts": copies})
    return data


def _n(value: float) -> float:
    return round(float(value), 3)


def _shape_json(model: dict[str, Any], copy: dict[str, Any]) -> dict[str, Any]:
    """Stage BP4: a shaped copy's kind, outline (length × width, finished), true edge lengths and bevels."""
    shaped = shaped_of(model, copy)
    if shaped is None:
        return {}
    data: dict[str, Any] = {"shape": shaped.kind, "outline": [list(p) for p in _points(shaped.outline())],
                            "edge_lengths": shaped.edge_lengths()}
    if shaped.bevels():
        data["bevels"] = shaped.bevels()
    return data


def imported(items: Iterable[dict[str, Any]]) -> list[tuple[str, int, BoundPart]]:
    """(label, unit number, specification with faces named by units) of a project file's bound parts, in an order
    that builds a bound part after the bound parts it stands on."""
    from mobilya.domain.bound.solver import order
    import re
    found = {}
    for index, item in enumerate(items):
        try:
            spec = BoundPart.from_json(item["spec"])
        except (KeyError, ValueError) as exc:
            raise FurnitureError(tr("The project file does not match its schema: {problem}", problem=str(exc))) from exc
        match = re.search(r"-B(\d+)$", item.get("id", "") or "")
        number = int(match.group(1)) if match else spec.number
        found[f"B{number}"] = (item.get("label", "") or spec.label, number, spec)
    ordered, cyclic = order({unit: spec for unit, (_, _, spec) in found.items()})
    if cyclic:
        raise FurnitureError(tr("The project file does not match its schema: {problem}",
                                problem=", ".join(cyclic)))
    return [found[unit] for unit in ordered]


# ---------------------------------------------------------------------------------------------- panel models
def own_models(data_dir: Path) -> list[PanelModel]:
    """The workshop's own panel models (an unreadable file is reported, never silently replaced)."""
    path = Path(data_dir) / FILE_NAME
    if not path.is_file():
        return []
    try:
        return panel_models.read_library(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The panel model file could not be read: {path}", path=str(path))) from exc


def library(catalog: Any, data_dir: Path) -> list[PanelModel]:
    """Every panel model: the catalogue's boards and the workshop's own."""
    defaults = panel_models.catalogue_models(getattr(catalog, "sheets", ()) or ())
    try:
        own = own_models(data_dir)
    except FurnitureError:
        own = []
    return panel_models.merged(defaults or [panel_models.DEFAULT_MODEL], own)


def _write_own(data_dir: Path, models: Iterable[PanelModel]) -> None:
    path = Path(data_dir) / FILE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(panel_models.library_data(sorted(models, key=lambda m: m.key)),
                                    ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(path)


def save_model(data_dir: Path, model: PanelModel, replace_existing: bool = False) -> str:
    """Add the workshop's own model; one with the same key and other values only with ``replace_existing``.
    Returns "added", "replaced" or "unchanged"."""
    own = own_models(data_dir)
    model = replace(model, source="")
    current = panel_models.find(own, model.key)
    if current == model:
        return "unchanged"
    if current is not None and not replace_existing:
        raise FurnitureError(tr("A panel model '{key}' already exists with other values; nothing was replaced.",
                                key=model.key))
    _write_own(data_dir, [m for m in own if m.key != model.key] + [model])
    return "replaced" if current is not None else "added"


def delete_model(data_dir: Path, key: str) -> None:
    own = own_models(data_dir)
    if panel_models.find(own, key) is None:
        raise FurnitureError(tr("Only the workshop's own panel models can be removed; '{key}' is not one.", key=key))
    _write_own(data_dir, [m for m in own if m.key != key])


def import_models(data_dir: Path, source: Path, replace_existing: bool = False, dry_run: bool = False):
    try:
        incoming = panel_models.read_library(json.loads(Path(source).read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The panel model file could not be read: {path}", path=str(source))) from exc
    except ValueError as exc:
        raise FurnitureError(str(exc)) from exc
    result = panel_models.import_models(own_models(data_dir), incoming, replace_existing)
    if not dry_run and (result.added or result.replaced):
        _write_own(data_dir, result.models)
    return result


def write_models(target: Path, models: Iterable[PanelModel], name: str = "") -> str:
    """A panel model file (created exclusively: an existing file is never overwritten)."""
    try:
        with Path(target).open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(panel_models.library_data(models, name), stream, ensure_ascii=False, indent=1)
            stream.write("\n")
    except FileExistsError as exc:
        raise FurnitureError(tr("The file already exists; nothing was overwritten.")) from exc
    return str(target)


def model_row(model: PanelModel) -> dict[str, Any]:
    return {**model.to_json(), "own": model.source != "catalogue",
            "banded_edges": [name for name, on in zip(EDGE_NAMES, model.edges) if on]}


__all__ = ["board_of", "describe_solution", "export_data", "face_jobs", "face_outline", "imported", "library",
           "model_row", "own_models", "parts", "rows", "save_model", "shape_notes", "shaped_of", "slot_fields",
           "slot_notes", "summary", "unit_ids"]
