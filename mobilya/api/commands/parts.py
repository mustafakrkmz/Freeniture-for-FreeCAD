"""Per-part exceptions (stages O1, O2, solid wood D+): what a part offers, the exception list, setting and
resetting exceptions; what "This part" shows, its up/down steps, native FreeCAD edits that can be kept, rebuilding a
cabinet by its rules.

The commands are thin and serve cabinets and solid-wood pieces alike (``name`` is either): for a cabinet
``mobilya.services.overrides`` and ``services.part_editor`` decide and ``LocalCad.change_parts`` builds the change,
for a piece ``mobilya.services.solid_overrides`` and ``LocalCad.change_solid_parts`` — the same checks as the panel
and the CAD layer, one FreeCAD transaction each. The "click to adjust" interface (O2) and an assistant use the same
commands.
"""
from dataclasses import asdict
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.services import overrides as ov
from mobilya.services import part_editor as pe
from mobilya.services import solid_overrides as so
from mobilya.services.exploded import ExplodeSettings
from mobilya.services.overrides import PART_TRANSACTIONS
from .. import preview
from ..registry import MODEL, READ, ApiError, command
from ..schemas import describe, name_schema
from .common import build_cabinet


def _role_schema() -> dict[str, Any]:
    return {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,63}$",
            "description": tr("Stable role of the part (from part_adjustable), e.g. shelf_02.")}


def _key_schema() -> dict[str, Any]:
    return {"type": "string", "pattern": "^[a-z][a-z_]{0,31}$", "description": tr(
        "The setting, as part_adjustable lists it: material, band_long, band_short, grain, deleted, support, "
        "height (mm), hinge_side, hinges (a door's number of hinges), hinge_angle, style, handle, handle_offset (mm), "
        "mount (the top: inside or over the sides), "
        "thickness (mm: a side, the top, the bottom, a shelf, a partition or an upright in its own thickness; the "
        "outer size stays), shape (a board's own shape: round corner=S1L1 radius=50; notch corner=S1L2 length=100 "
        "width=70; arch edge=L2 rise=50 …, see part_shape_sketch); solid wood: species, length_offset (mm), "
        "height, thickness, elevation (mm), deleted.")}


def _changes_schema() -> dict[str, Any]:
    return {"type": "array", "minItems": 1, "description": tr(
        "Settings to change together (all or none): role, key and the new value; value null = back to the rule."),
        "items": {"type": "object", "additionalProperties": False, "required": ["role", "key", "value"],
                  "properties": {"role": _role_schema(), "key": _key_schema(),
                                 "value": {"type": ["number", "string", "boolean", "null"], "description": describe(
                                     "New value (mm for lengths); null = back to the rule")}}}}


class _Target:
    """A cabinet or a solid-wood piece with the service that decides its exceptions."""

    def __init__(self, session: Any, name: str) -> None:
        self.solid = not session.light and any(m["name"] == name for m in session.solids()) and \
            not any(c["name"] == name for c in session.cabinets())
        if self.solid:
            from mobilya.domain.solid.model import SolidFurniture
            self.model = session.solid(name)
            self.spec = SolidFurniture(**self.model["parameters"])
            self.elevation = 0.0
        else:
            self.model = session.cabinet(name)
            self.spec = build_cabinet(self.model["parameters"], None)
            self.elevation = float(self.model.get("placement", {}).get("z", 0.0))

    def call(self, function: str, *args: Any) -> Any:
        if self.solid:
            return getattr(so, function)(self.spec, *args)
        return getattr(ov, function)(self.spec, *args, self.elevation)

    def kind(self, role: str) -> str | None:
        return (so if self.solid else ov).part_kind(self.spec, role)

    def editable(self) -> list:
        return (so if self.solid else ov).editable_parts(self.spec)

    def missing(self, role: str) -> str:
        return tr("{part} is not in the piece now.", part=role) if self.solid else \
            tr("{part} is not in the cabinet now.", part=role)



def _cabinet(session: Any, name: str) -> tuple[Cabinet, dict[str, Any], float]:
    """The cabinet's spec, model and elevation (the O2 commands serve cabinets only)."""
    target = _Target(session, name)
    if target.solid:
        raise ValueError(tr("{part} follows the rules only; it has no part settings.", part=name))
    return target.spec, target.model, target.elevation

def _rows(target: _Target) -> list[dict[str, Any]]:
    return [asdict(row) for row in target.call("exceptions")]


def _adjustable(item: Any) -> dict[str, Any]:
    data = asdict(item)
    data.pop("extra", None)
    data["choices"] = [{"value": value, "label": label} for value, label in item.choices]
    return data


# ---------------------------------------------------------------------------------------------- reading
@command("part_adjustable", "What a part can change",
         "Without a role: every part and door of the cabinet that can take an exception, with its kind (shelf, door, "
         "front, board), or every part of a solid-wood piece (leg, rail, stretcher, slat, plank, part). With a role: "
         "its settings with kind, unit, range, allowed steps (e.g. the 32 mm pin row through the rule height), "
         "current value, rule value and whether it is changed.",
         access=READ, needs_document=True, required=("name",),
         properties=lambda: {"name": name_schema(), "role": _role_schema()},
         examples=({"name": "Cabinet", "role": "shelf_02"},))
def part_adjustable(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    target = _Target(session, args["name"])
    role = args.get("role")
    if role is None:
        return {"name": target.model["name"], "parts": [asdict(info) for info in target.editable()],
                "summary": target.call("summary")}
    kind = target.kind(role)
    if kind is None:
        raise ApiError(target.missing(role), "not_found")
    return {"name": target.model["name"], "role": role, "kind": kind,
            "settings": [_adjustable(item) for item in target.call("adjustable", role)]}


@command("part_exceptions", "List the part exceptions",
         "Every exception of the cabinet with its state: applied, orphan (the rules took its part away; kept and "
         "applied again when the part comes back) or blocked (cannot be applied now), the reason and what it does "
         "in words.",
         access=READ, needs_document=True, required=("name",),
         properties=lambda: {"name": name_schema(), "orphans_only": {"type": "boolean", "default": False,
                                                                      "description": tr("Only the orphans.")}},
         examples=({"name": "Cabinet"},))
def part_exceptions(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    target = _Target(session, args["name"])
    rows = _rows(target)
    if args.get("orphans_only"):
        rows = [row for row in rows if row["state"] == "orphan"]
    return {"name": target.model["name"], "exceptions": rows, "summary": target.call("summary")}


# ---------------------------------------------------------------------------------------------- changing
def _planned(session: Any, args: dict[str, Any]) -> tuple[_Target, Any]:
    target = _Target(session, args["name"])
    changes = [(item["role"], item["key"], item["value"]) for item in args["changes"]]
    return target, target.call("change", changes)


def _check_change(session: Any, args: dict[str, Any]) -> None:
    if args.get("title", "Change part") not in PART_TRANSACTIONS:
        raise ValueError(tr("Unknown panel operation."))
    if session.light:            # the panel's own call: the CAD layer runs the same check in its transaction
        return
    _planned(session, args)


def _change(session: Any, args: dict[str, Any], dry_run: bool, title: str) -> dict[str, Any]:
    changes = [(item["role"], item["key"], item["value"]) for item in args["changes"]]
    if session.light and not dry_run:
        if args.get("solid"):           # the panel's own call for the selected solid-wood piece
            session.cad.change_solid_parts(session.document, args["name"], changes, title)
        else:
            session.cad.change_parts(session.document, args["name"], changes, title)
        return {"document": session.document, "name": args["name"]}
    target, after = _planned(session, args)
    before, model = target.spec, target.model
    target.spec = after
    if dry_run:
        if target.solid:
            woods = session.catalog.woods(after)
            result = preview.solid_preview(after, woods[after.species], model.get("label", ""),
                                           preview.piece_ids(session).get(model["name"], ""), woods)
        else:
            result = preview.cabinet_preview(after, model.get("label", ""), preview.project_units(session).get(
                model["name"], ""), target.elevation)
        result.update(exceptions=_rows(target), changed=after != before)
        return result
    cad = session.require_cad()
    if target.solid:
        done = cad.change_solid_parts(session.document, model["name"], changes, title)
    else:
        done = cad.change_parts(session.document, model["name"], changes, title)
    session.changed()
    if target.solid:
        from mobilya.domain.solid.checks import check_solid
        woods = session.catalog.woods(after)
        warnings = [{"code": w.code, "message": w.message} for w in check_solid(after, woods[after.species], woods)]
    else:
        warnings = preview.warnings(after)
    return {"document": session.document, "name": model["name"], "changed": bool(done.get("changed")),
            "exceptions": _rows(target), "warnings": warnings}


@command("part_change", "Change parts of a cabinet",
         "Sets (or with null resets) exceptions of single parts after the rules: a shelf on its pin row, fixed or "
         "left out, a door on the other hinge side, framed or glass, another handle or its position, another material, "
         "edge banding or grain; on a solid-wood piece one leg longer or shorter (levelling), one rail higher, lower, "
         "thicker or thinner, a stretcher moved or left out, a slat left out, a part in another species. Several "
         "settings are checked together and built together; an impossible one is refused with the reason. One Undo "
         "step (none when nothing changes).",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "changes"), check=_check_change,
         properties=lambda: {"name": name_schema(), "changes": _changes_schema(),
                             "title": {"type": "string", "enum": list(PART_TRANSACTIONS), "default": "Change part",
                                       "description": tr("Name of the Undo step.")},
                             "solid": {"type": "boolean", "default": False,
                                       "description": tr("The name is a solid-wood piece (the panel's own calls).")}},
         examples=({"name": "Cabinet", "changes": [{"role": "shelf_02", "key": "height", "value": 512}]},
                   {"name": "Cabinet", "changes": [{"role": "door_1", "key": "hinge_side", "value": "right"},
                                                   {"role": "door_1", "key": "handle_offset", "value": -100}]}))
def part_change(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _change(session, args, dry_run, args.get("title", "Change part"))


def _reset_changes(session: Any, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    rows = [row for row in _Target(session, args["name"]).call("exceptions") if row.role == args["role"]
            and (args.get("key") is None or row.key == args["key"] or (args["key"] == "height" and row.key == "rows"))]
    title = "Remove part exception" if all(row.state == "orphan" for row in rows) else "Reset part to the rule"
    return [{"role": row.role, "key": row.key, "value": None} for row in rows], title


def _check_reset(session: Any, args: dict[str, Any]) -> None:
    _reset_changes(session, args)


@command("part_reset", "Back to the rule",
         "Makes a part as the rules make it again: one setting (key) or every exception of the part; an exception "
         "whose part is gone is removed. One Undo step (none when the part has no exception).",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "role"), check=_check_reset,
         properties=lambda: {"name": name_schema(), "role": _role_schema(), "key": _key_schema()},
         examples=({"name": "Cabinet", "role": "shelf_02"},))
def part_reset(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    changes, title = _reset_changes(session, args)
    if not changes:                     # already as the rule makes it: nothing to do, no Undo step
        return {"document": session.document, "name": args["name"], "changed": False}
    return _change(session, {"name": args["name"], "changes": changes}, dry_run, title)


# ---------------------------------------------------------------------------------------------- stage O2
def _roles_schema() -> dict[str, Any]:
    return {"type": "array", "minItems": 1, "items": _role_schema(), "description": tr(
        "The selected parts (several of one kind change together; mixed kinds share only the common settings).")}


def _focus_schema() -> dict[str, Any]:
    return {"type": "string", "enum": ["", "handle"], "default": "",
            "description": tr("handle: only the handle of the doors or drawer fronts (as when a handle is clicked).")}


def _clicked_schema() -> dict[str, Any]:
    return {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,63}(::[a-z][a-z0-9_]{0,31})?$", "description": tr(
        "Role of a clicked object: a part, its drilled cut, a frame part or a handle (shelf_02::drilled, "
        "door_1::handle).")}


def _setting(item: pe.Setting) -> dict[str, Any]:
    data = asdict(item)
    data["choices"] = [{"value": value, "label": label} for value, label in item.choices]
    return data


def _page(page: pe.PartPage) -> dict[str, Any]:
    data = asdict(page)
    data["settings"] = [_setting(item) for item in page.settings]
    data["exceptions"] = [asdict(row) for row in page.exceptions]
    data["roles"], data["names"] = list(page.roles), list(page.names)
    return data


def _selected(args: dict[str, Any]) -> list[str]:
    roles = list(args.get("roles") or [])
    if args.get("role"):
        roles.insert(0, args["role"])
    if not roles:
        raise ValueError(tr("Click a part of the cabinet first."))
    return list(dict.fromkeys(roles))


def _targets(spec: Cabinet, args: dict[str, Any]) -> tuple[list[str], str]:
    roles, focus = [], args.get("focus", "")
    for clicked in _selected(args):
        found = pe.target(spec, clicked)
        if found is None:
            raise ValueError(tr("{part} follows the rules only; it has no part settings.", part=clicked))
        roles.append(found.role)
        focus = focus or found.focus
    return list(dict.fromkeys(roles)), focus


def _check_describe(session: Any, args: dict[str, Any]) -> None:
    spec, _, elevation = _cabinet(session, args["name"])
    roles, focus = _targets(spec, args)
    pe.describe(spec, roles, elevation, focus)


@command("part_describe", "What 'This part' shows",
         "The page of one or several clicked parts: their kind, name, the settings they share with the current and "
         "the rule value (various when the parts differ), the up/down step (one 32 mm pin row for shelves, 10 mm for "
         "handles), the allowed range, and their exceptions with state and reason. A clicked object may also be a "
         "drilled cut, a frame part or a handle (shelf_02::drilled, door_1_stile_l, door_1::handle).",
         access=READ, needs_document=True, required=("name",), check=_check_describe,
         properties=lambda: {"name": name_schema(), "role": _clicked_schema(),
                             "roles": {**_roles_schema(), "items": _clicked_schema()}, "focus": _focus_schema()},
         examples=({"name": "Cabinet", "roles": ["shelf_01", "shelf_02"]}, {"name": "Cabinet", "role": "door_1::handle"}))
def part_describe(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    spec, model, elevation = _cabinet(session, args["name"])
    roles, focus = _targets(spec, args)
    page = pe.describe(spec, roles, elevation, focus)
    return {"name": model["name"], "label": model.get("label", ""), **_page(page)}


def _step_args(session: Any, args: dict[str, Any]) -> dict[str, Any]:
    spec, _, elevation = _cabinet(session, args["name"])
    changes = pe.step_changes(spec, _selected(args), args["key"], args["direction"], elevation, args.get("count", 1))
    return {"name": args["name"], "changes": [{"role": r, "key": k, "value": v} for r, k, v in changes]}


def _check_step(session: Any, args: dict[str, Any]) -> None:
    _planned(session, _step_args(session, args))


@command("part_step", "Move parts up or down",
         "The up/down buttons of 'This part': every selected shelf one hole of its 32 mm pin row (height), or every "
         "selected handle 10 mm (handle_offset), up (+1) or down (-1), count times. Checked like part_change; one Undo "
         "step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "key", "direction"), check=_check_step,
         properties=lambda: {"name": name_schema(), "role": _role_schema(), "roles": _roles_schema(),
                             "key": {"type": "string", "enum": ["height", "handle_offset"], "description": tr(
                                 "height: shelves on their pin row; handle_offset: handles.")},
                             "direction": {"type": "integer", "enum": [-1, 1], "description": tr("+1 up, -1 down.")},
                             "count": {"type": "integer", "minimum": 1, "maximum": 50, "default": 1,
                                       "description": tr("How many steps at once.")}},
         examples=({"name": "Cabinet", "roles": ["shelf_02"], "key": "height", "direction": 1},))
def part_step(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _change(session, _step_args(session, args), dry_run, "Change part")


@command("part_native_edits", "Parts changed in FreeCAD itself",
         "Freeniture parts edited natively in FreeCAD (moved with the Placement dialog, resized, another PanelMaterial, a "
         "handle moved or deleted) and, for each, how it can be kept as a part exception (proposals with the changes "
         "for part_change, already checked) or why it cannot (the next rebuild restores the rule).",
         access=READ, needs_document=True, required=("name",),
         properties=lambda: {"name": name_schema()}, examples=({"name": "Cabinet"},))
def part_native_edits(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    spec, model, elevation = _cabinet(session, args["name"])
    edits = list(model.get("native_edits", []))
    found = []
    for item in pe.capture(spec, edits, elevation):
        found.append({"role": item.role, "part": item.part, "text": item.text, "reason": item.reason,
                      "sticky": item.sticky, "proposals": [
                          {"label": p.label, "changes": [{"role": r, "key": k, "value": v} for r, k, v in p.changes]}
                          for p in item.proposals]})
    return {"name": model["name"], "edits": edits, "captures": found}


@command("cabinet_rebuild", "Rebuild a cabinet by its settings",
         "Builds the cabinet again exactly as its rules and part exceptions make it: parts moved, resized, turned or "
         "given another material in FreeCAD itself go back. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name",),
         check=lambda session, args: None if session.light else session.cabinet(args["name"]),
         properties=lambda: {"name": name_schema()}, examples=({"name": "Cabinet"},))
def cabinet_rebuild(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if session.light and not dry_run:
        session.cad.rebuild_cabinet(session.document, args["name"])
        return {"document": session.document, "name": args["name"]}
    model = session.cabinet(args["name"])
    if dry_run:
        return {"name": model["name"], "edits": list(model.get("native_edits", []))}
    session.require_cad().rebuild_cabinet(session.document, model["name"])
    session.changed()
    return {"document": session.document, "name": model["name"], "restored": len(model.get("native_edits", []))}


@command("cabinet_explode", "Exploded view settings of a cabinet",
         "Stores how far the cabinet is pulled apart in its exploded view and the parts moved their own way (X/Y/Z or "
         "an angle and a distance). The parts, holes and outputs stay as they are. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "settings"),
         check=lambda session, args: ExplodeSettings.from_json(args["settings"]),
         properties=lambda: {"name": name_schema(), "settings": {"type": ["object", "string"], "description": tr(
             "factor (0–3) and parts: for each part role, mode xyz with x, y, z (mm) or mode polar with angle, elevation "
             "(degrees) and distance (mm).")}},
         examples=({"name": "Cabinet", "settings": {"factor": 0.8, "parts": {"top": {"mode": "xyz", "z": 300}}}},))
def cabinet_explode(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    settings = ExplodeSettings.from_json(args["settings"])
    if dry_run:
        return {"name": args["name"], "settings": settings.to_json()}
    if not session.light:
        session.cabinet(args["name"])
    result = session.require_cad().set_explode(session.document, args["name"], settings.to_json())
    session.changed()
    return result


__all__ = ["cabinet_explode", "cabinet_rebuild", "part_adjustable", "part_change", "part_describe", "part_exceptions",
           "part_native_edits", "part_reset", "part_step"]
