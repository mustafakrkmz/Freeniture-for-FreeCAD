"""The panel's model changes through the command layer (used by ``mobilya.ui.tasks.run_task``).

The panel has already decided everything (full specification, label, position, which neighbours move),
so its calls are passed on as they are: the command validates them with the domain's rules and calls
the same CAD function as before, in one transaction. Nothing is read from the model in between
(``Session.light``), so the panel is as fast as before and every message is the same.
"""
from typing import Any

from .session import Session

# panel task kind -> command
KINDS = {"create": "cabinet_create", "update": "cabinet_update", "delete": "cabinet_delete",
         "units_change": "units_change", "solid_create": "solid_create", "solid_update": "solid_update",
         "solid_delete": "solid_delete", "room_create": "room_create", "room_update": "room_update",
         "room_delete": "room_delete", "kitchen_create": "kitchen_create", "part_change": "part_change",
         "rebuild": "cabinet_rebuild", "solid_part_change": "part_change",
         # Stage BP1: bound parts; the payload names the bound part in "bound".
         "bound_create": "bound_create", "bound_update": "bound_update", "bound_delete": "bound_delete",
         "bound_rebuild": "bound_rebuild",
         # Stage BP5: an own template made again, a box of faces added.
         "own_template_create": "own_template_create", "face_box_create": "face_box_create",
         "explode": "cabinet_explode", "sheets": "drawing_sheets", "assembly_note": "assembly_note",
         "face_box_update": "face_box_update", "face_box_adopt": "face_box_adopt",   # reference volumes
         "rules_project": "rules_project",
         "shape_sketch": "part_shape_sketch", "shape_take": "part_shape_take"}    # November 2026: a board's shape
BOUND_KINDS = {"bound_create", "bound_update", "bound_delete", "bound_rebuild"}
# The furniture canvas: the page's arguments as they are (the command checks them against the project).
CANVAS_KINDS = {"canvas_create", "canvas_split", "canvas_split_equal", "canvas_merge", "canvas_move", "canvas_divider",
                "canvas_outer", "canvas_edge", "canvas_space", "canvas_function", "canvas_resize", "canvas_delete",
                "canvas_fronts", "canvas_top", "canvas_plinth", "canvas_template_create", "canvas_template_save",
                "model_undo", "model_redo",            # the canvas page: Ctrl+Z / Ctrl+Y on the drawing
                "canvas_grow", "canvas_remove", "canvas_import",
                "canvas_align", "canvas_separate", "canvas_duplicate", "canvas_push",
                "canvas_space_size", "canvas_cover", "canvas_uncover"}
KINDS.update({kind: kind for kind in CANVAS_KINDS})
TEMPLATE_KINDS = {"own_template_create", "face_box_create", "face_box_update", "face_box_adopt", "rules_project"}


def _given(values: dict[str, Any]) -> dict[str, Any]:
    """The arguments without the ones left empty (None = keep, as the CAD layer reads it)."""
    return {key: value for key, value in values.items() if value is not None}


def _args(kind: str, payload: dict[str, Any], selected: str | None) -> dict[str, Any]:
    if kind in ("create", "solid_create"):
        return _given({"spec": payload["spec"], "label": payload.get("label"), "placement": payload.get("placement")})
    if kind == "update":
        return _given({"name": selected, "spec": payload["spec"], "label": payload.get("label"),
                       "placement": payload.get("placement"), "keep_run": False})
    if kind == "solid_update":
        return _given({"name": payload.get("solid"), "spec": payload["spec"], "label": payload.get("label"),
                       "placement": payload.get("placement")})
    if kind == "delete":
        return {"name": selected}
    if kind == "solid_delete":
        return {"name": payload.get("solid")}
    if kind == "units_change":
        return {"units": [_given(unit) for unit in payload["units"]], "title": payload.get("title", "Fit run to wall")}
    if kind == "room_create":
        return _given({"room": payload["room"], "label": payload.get("label")})
    if kind == "room_update":
        return {"room": payload["room"], "moves": list(payload.get("moves", []))}
    if kind == "part_change":           # stage O1: [(role, key, value or None)] of the selected cabinet
        return {"name": selected, "title": payload.get("title", "Change part"),
                "changes": [{"role": role, "key": key, "value": value} for role, key, value in payload["changes"]]}
    if kind == "explode":
        return {"name": payload["name"], "settings": payload["settings"]}
    if kind == "assembly_note":         # November 2026: the user's note on a page of the assembly guide
        return {"name": payload["name"], "page": payload["page"], "text": payload.get("text", "")}
    if kind == "sheets":                # November 2026: the project's drawing sheets
        return {"sheets": payload["sheets"]}
    if kind in ("shape_sketch", "shape_take"):     # November 2026: a board's shape in the Sketcher, and back
        return {"name": selected, "role": payload["role"]}
    if kind == "rebuild":               # stage O2: native edits of the selected cabinet's parts go back
        return {"name": selected}
    if kind == "solid_part_change":     # stage D+: the same for the parts of the selected solid-wood piece
        return {"name": payload.get("solid"), "solid": True, "title": payload.get("title", "Change part"),
                "changes": [{"role": role, "key": key, "value": value} for role, key, value in payload["changes"]]}
    if kind == "bound_create":
        return _given({"spec": payload["spec"], "label": payload.get("label")})
    if kind == "bound_update":
        return _given({"name": payload.get("bound"), "spec": payload["spec"], "label": payload.get("label")})
    if kind == "bound_delete":
        return {"name": payload.get("bound")}
    if kind == "kitchen_create":
        return _given({"room": payload.get("room"), "units": payload["units"], "label": payload.get("label"),
                       "title": payload.get("title")})
    if kind in TEMPLATE_KINDS or kind in CANVAS_KINDS:      # stage BP5, the canvas: the arguments as they are
        return dict(payload.get("args") or {})
    return {}


def run(kind: str, payload: dict[str, Any], cad: Any, document: str | None, selected: str | None
        ) -> tuple[str | None, str | None, str | None]:
    """Run one panel change; returns (document, selected cabinet, solid-wood piece) as ``run_task`` keeps them
    (stage BP1: for the bound part kinds the third value is the bound part)."""
    settings = None
    if payload.get("data_dir"):             # the panel's own user data (canvas templates): the app's settings
        from dataclasses import replace
        from pathlib import Path
        from mobilya.settings import Settings
        settings = replace(Settings.default(), data_dir=Path(payload["data_dir"]))
    session = Session(cad, document, settings)
    session.light = True
    result = session.execute(KINDS[kind], _args(kind, payload, selected))
    document = session.document
    solid = payload.get("solid")
    if kind == "create":
        selected = result["name"]
    elif kind == "delete":
        selected = None
    elif kind == "solid_create":
        solid = result["name"]
    elif kind == "solid_delete":
        solid = None
    elif kind == "kitchen_create":
        selected = result["names"][0] if result["names"] else selected
    elif kind == "own_template_create":     # stage BP5: the main cabinet is selected
        selected = (result.get("cabinets") or [selected])[0]
    if kind in BOUND_KINDS:
        solid = result.get("name") if kind in ("bound_create", "bound_update") else None
    return document, selected, solid
