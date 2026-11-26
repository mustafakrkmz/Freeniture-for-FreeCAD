"""Solid-wood pieces (tables, coffee tables, benches, chairs): create, change, delete; one Undo step each."""
from dataclasses import asdict
from typing import Any

from mobilya.domain.solid.model import SolidFurniture, kind_name
from mobilya.i18n import tr
from .. import preview
from ..registry import MODEL, ApiError, command
from ..schemas import label_schema, name_schema, placement_schema, solid_spec_schema
from .common import check_label, check_placement, merged_placement, numbered, spec_values

PIECE_GAP = 400.0          # as the panel (ui/solid_panel.py): between automatically placed pieces
ROOM_SETBACK = 800.0       # their back edge stands this far in front of the cabinet fronts


def _preset_key() -> dict[str, Any]:
    from mobilya.domain.solid.presets import SOLID_PRESETS
    return {"type": "string", "enum": [p.key for p in SOLID_PRESETS],
            "description": tr("Template to start from (see templates_list); spec overrides its values.")}


def _create_properties() -> dict[str, Any]:
    return {"preset": _preset_key(), "spec": solid_spec_schema(), "label": label_schema(),
            "placement": placement_schema("Exact position; without it the piece stands to the right of the others, "
                                          "in front of the cabinets.")}


def _build(base: dict[str, Any], overrides: dict[str, Any] | None) -> SolidFurniture:
    return SolidFurniture(**spec_values(SolidFurniture, {**base, **(overrides or {})}, tr("Solid-wood piece")))


def _new_piece(args: dict[str, Any]) -> tuple[SolidFurniture, Any]:
    from mobilya.domain.solid.presets import PRESETS_BY_KEY, default_for
    from mobilya.domain.solid.model import KINDS
    key = args.get("preset")
    spec = args.get("spec") or {}
    if key is None:
        # What a new piece of the type starts from in the panel (its default template).
        kind = spec.get("kind", "table")
        base = asdict(default_for(kind)) if kind in KINDS else {}
        return _build(base, spec), None
    preset = PRESETS_BY_KEY.get(key)
    if preset is None:
        raise ApiError(tr("Unknown template: {key}", key=key), "not_found")
    return _build({"kind": preset.kind, **preset.spec}, spec), preset


def _check_create(session: Any, args: dict[str, Any]) -> None:
    _new_piece(args)
    check_label(args.get("label"), "piece")
    check_placement(args.get("placement"), "piece")


def _outer(model: dict[str, Any]) -> tuple[float, float, float]:
    return SolidFurniture(**model["parameters"]).outer_size


def _auto_placement(session: Any, spec: SolidFurniture) -> dict[str, float]:
    others = session.solids()
    right = max((m.get("placement", {}).get("x", 0.0) + _outer(m)[0] for m in others), default=None)
    x = 0.0 if right is None else right + PIECE_GAP
    return {"x": x, "y": -ROOM_SETBACK - spec.width, "z": 0.0, "rotation": 0.0}


@command("solid_create", "Create a solid-wood piece",
         "Adds a table, coffee table, bench, chair (also with arms) or trestle table from a template and/or "
         "parameters, each part a separate solid with its joints cut. One Undo step.",
         access=MODEL, undo_steps=1, properties=_create_properties, check=_check_create,
         examples=({"preset": "dining_table_6", "spec": {"species": "Oak"}},))
def solid_create(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    spec, preset = _new_piece(args)
    if session.light and not dry_run:
        document = session.document or session.require_cad().new_project()
        name = session.cad.create_solid(document, asdict(spec), args.get("label"), args.get("placement"))["name"]
        session.document = document
        return {"document": document, "name": name}
    labels = {m.get("label", "") for m in session.solids()}
    if args.get("label"):
        label = args["label"].strip()
    elif preset is not None:
        label = numbered(preset.title, labels)
    else:
        count = sum(1 for m in session.solids() if m["parameters"].get("kind") == spec.kind)
        label = f"{kind_name(spec.kind)} {count + 1}"
    placement = merged_placement({}, args["placement"]) if args.get("placement") else _auto_placement(session, spec)
    if dry_run:
        result = preview.solid_preview(spec, session.catalog.species_for(spec.species), label,
                                       preview.next_piece_id(session), session.catalog.woods(spec))
        result["placement"] = placement
        return result
    cad = session.require_cad()
    document = session.document or cad.new_project()
    name = cad.create_solid(document, asdict(spec), label, placement)["name"]
    session.document = document
    session.changed()
    return {"document": document, "name": name, "label": label, "placement": placement,
            "unit_id": preview.piece_ids(session).get(name, "")}


def _update_properties() -> dict[str, Any]:
    return {"name": name_schema("solid"), "spec": solid_spec_schema(), "label": label_schema(),
            "placement": placement_schema("New position; the values not given stay as they are.")}


def _changed(session: Any, args: dict[str, Any]) -> tuple[SolidFurniture, dict[str, Any] | None]:
    spec = args.get("spec") or {}
    if session.light and set(spec) >= set(SolidFurniture.__dataclass_fields__):
        return _build({}, spec), None
    model = session.solid(args["name"])
    return _build(model["parameters"], spec), model


def _check_update(session: Any, args: dict[str, Any]) -> None:
    _changed(session, args)
    check_label(args.get("label"), "piece")
    check_placement(args.get("placement"), "piece")


@command("solid_update", "Change a solid-wood piece",
         "Changes parameters, name or position of a solid-wood piece; only the values given change. Every part "
         "keeps its identity. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, properties=_update_properties, required=("name",),
         check=_check_update, examples=({"name": "SolidPiece", "spec": {"length": 1600}},))
def solid_update(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    spec, model = _changed(session, args)
    name = args["name"]
    if model is None:
        session.cad.update_solid(session.document, name, asdict(spec), args.get("label"), args.get("placement"))
        return {"document": session.document, "name": name}
    label = args["label"].strip() if args.get("label") else model.get("label")
    placement = merged_placement(model.get("placement", {}), args.get("placement"))
    if dry_run:
        result = preview.solid_preview(spec, session.catalog.species_for(spec.species), label,
                                       preview.piece_ids(session).get(name, ""), session.catalog.woods(spec))
        result["placement"] = placement
        return result
    session.cad.update_solid(session.document, name, asdict(spec), label, placement)
    return {"document": session.document, "name": name, "label": label, "placement": placement}


@command("solid_delete", "Delete a solid-wood piece",
         "Deletes a solid-wood piece and its parts; FreeCAD's Undo brings it back. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, properties=lambda: {"name": name_schema("solid")},
         required=("name",), check=lambda session, args: None if session.light else session.solid(args["name"]))
def solid_delete(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if dry_run:
        model = session.solid(args["name"])
        return {"name": model["name"], "label": model.get("label", ""), "part_count": model.get("part_count", 0)}
    session.cad.delete_solid(session.document, args["name"])
    return {"document": session.document, "name": args["name"]}
