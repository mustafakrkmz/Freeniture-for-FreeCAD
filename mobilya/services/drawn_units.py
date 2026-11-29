"""The units the drawings draw, from an inspected project (November 2026). Pure Python.

Every cabinet is drawn with the bound boards placed in it (``bound.root_host``: a shelf bound to a bound partition
in the cabinet is in it too) and the holes of their joints; the bound parts placed in no cabinet are drawn as units
of their own, one for each object they stand in: a reference volume (a carcass built of bound parts), the room
(shelves in a niche, between two walls) or a free plane. Those boards are in their own frames; a unit takes them in
the frame they share, or in the world's when they differ (a frame turned by a right angle only: a board turned
otherwise cannot be drawn square to the views and is left out, with its name in ``skipped``).

``units(project)`` gives ``({name: Assembly}, {name: inspected cabinet}, [skipped labels])``; a cabinet keeps its
FreeCAD name, a unit of bound boards is named ``bound:<object>``.
"""
from dataclasses import astuple, replace
from typing import Any

from mobilya.domain.assembly import Assembly
from mobilya.i18n import tr

PREFIX = "bound:"
AXES = "XYZ"


def _usable(models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [m for m in models if "error" not in m and m.get("copies")]


def _boards(model: dict[str, Any]) -> tuple[list, list, list]:
    """(boards, holes, grooves) of a bound part in its own frame."""
    from mobilya.services.bound_joints import boards_of, copy_grooves, copy_holes
    parts = boards_of(model).parts()
    holes = [h for copy in model.get("copies", ()) for h in copy_holes(model, copy["role"])]
    grooves = [g for copy in model.get("copies", ()) for g in copy_grooves(model, copy["role"])]
    return parts, holes, grooves


def _frame_of(model: dict[str, Any]) -> Any:
    from mobilya.domain.bound.geometry import Frame
    from mobilya.domain.bound.solver import Memory
    if model.get("frame"):
        return Frame.from_json(model["frame"])
    return Memory.from_json(model.get("memory")).frame or Frame()


def _square(frame: Any) -> bool:
    return not frame.tilted and abs((frame.angle / 90.0) - round(frame.angle / 90.0)) < 1e-6


def _to_world(frame: Any, parts: list, holes: list, grooves: list) -> tuple[list, list, list]:
    """Boards (and their holes and grooves, part-local) of a square frame in the world's axes."""
    turned = {}                                         # frame axis -> (world axis, sign)
    for i in range(3):
        d = frame.direction(tuple(1.0 if k == i else 0.0 for k in range(3)))
        axis = max(range(3), key=lambda k: abs(d[k]))
        turned[i] = (axis, 1.0 if d[axis] > 0 else -1.0)

    def face(text: str) -> str:
        if len(text) != 2 or text[0] not in AXES:
            return text
        axis, sign = turned[AXES.index(text[0])]
        positive = (text[1] == "+") == (sign > 0)
        return AXES[axis] + ("+" if positive else "-")
    moved, lows = [], {}
    for part in parts:
        a = frame.world(part.position)
        b = frame.world(tuple(p + s for p, s in zip(part.position, part.size)))
        low = tuple(round(min(a[k], b[k]), 6) for k in range(3))
        size = tuple(round(abs(b[k] - a[k]), 6) for k in range(3))
        lows[part.role] = (part, low)
        moved.append(replace(part, position=low, size=size,
                             thickness_axis=AXES[turned[AXES.index(part.thickness_axis)][0]],
                             grain_axis=AXES[turned[AXES.index(part.grain_axis)][0]] if part.grain_axis else "",
                             **({"banded": tuple(face(f) for f in part.banded)} if hasattr(part, "banded") else {})))

    def point(role: str, local: tuple) -> tuple:
        part, low = lows[role]
        world = frame.world(tuple(part.position[k] + local[k] for k in range(3)))
        return tuple(round(world[k] - low[k], 6) for k in range(3))

    new_holes = []
    for hole in holes:
        if hole.role not in lows:
            continue
        d = frame.direction(hole.direction)
        new_holes.append(replace(hole, origin=point(hole.role, hole.origin), face=face(hole.face),
                                 direction=tuple(round(v, 9) + 0.0 for v in d)))
    new_grooves = []
    for groove in grooves:
        if groove.role not in lows:
            continue
        a, b = point(groove.role, groove.low), point(groove.role, groove.high)
        new_grooves.append(replace(groove, face=face(groove.face), low=tuple(min(a[k], b[k]) for k in range(3)),
                                   high=tuple(max(a[k], b[k]) for k in range(3))))
    return moved, new_holes, new_grooves


def _label_of(project: dict[str, Any], host: str) -> str:
    for box in project.get("face_boxes", []) or []:
        if box.get("name") == host:
            return str(box.get("label") or host)
    room = project.get("room") or {}
    if host and room.get("name") == host:
        return tr("Bound parts in the room")
    return tr("Bound parts")


def units(project: dict[str, Any] | None) -> tuple[dict[str, Assembly], dict[str, dict], list[str]]:
    from mobilya.domain.cabinet import Cabinet
    from mobilya.domain.drilling import model_extra
    from mobilya.services.bound import root_host
    project = project or {}
    bound = _usable(project.get("bound", []) or [])
    all_bound = [m for m in project.get("bound", []) or [] if "error" not in m]
    hosts = {m.get("name", ""): root_host(all_bound, m) for m in bound}
    found: dict[str, Assembly] = {}
    models: dict[str, dict] = {}
    cabinet_names = set()
    for model in project.get("cabinets", []) or []:
        if "error" in model:
            continue
        try:
            cabinet = Cabinet.of(model["parameters"])
        except (KeyError, TypeError, ValueError):
            continue
        cabinet_names.add(model["name"])
        boards, holes, grooves = [], [], []
        for part in bound:
            if hosts[part.get("name", "")] == model["name"]:
                b, h, g = _boards(part)
                boards += b
                holes += h
                grooves += g
        found[model["name"]] = Assembly(model["name"], model.get("label", model["name"]), cabinet, tuple(boards),
                                        tuple(holes), tuple(grooves), model_extra(model),
                                        float((model.get("placement") or {}).get("z", 0.0)))
        models[model["name"]] = model
    groups: dict[str, list] = {}
    for part in bound:
        host = hosts[part.get("name", "")]
        if host not in cabinet_names:
            groups.setdefault(host, []).append(part)
    skipped: list[str] = []
    for host, members in groups.items():
        frames = {astuple(_frame_of(m)) for m in members}
        boards, holes, grooves = [], [], []
        for part in members:
            b, h, g = _boards(part)
            if len(frames) > 1:
                frame = _frame_of(part)
                if not _square(frame):
                    skipped.append(str(part.get("label") or part.get("name", "")))
                    continue
                b, h, g = _to_world(frame, b, h, g)
            boards += b
            holes += h
            grooves += g
        if boards:
            name = PREFIX + host
            found[name] = Assembly(name, _label_of(project, host), None, tuple(boards), tuple(holes), tuple(grooves))
    return found, models, skipped


__all__ = ["PREFIX", "units"]
