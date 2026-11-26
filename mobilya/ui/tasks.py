"""Model operations requested by the panel; each returns the fresh native state of the project.

They run in FreeCAD's GUI thread (FreeCAD documents are not thread-safe); each mutation is one
document transaction, so FreeCAD's own Undo reverts it in one step. Model changes of cabinets, solid-wood
pieces, the room and kitchens go through the command layer (``mobilya.api.panel``), the same validated
commands scripts, batch jobs and assistants use.
"""
from pathlib import Path
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.domain.production import clean_project_code
from mobilya.services.cutlist import export_csv, from_model, from_project, group_rows, unit_ids
from mobilya.api import panel as api_panel

MUTATIONS = {"create", "update", "delete"}
KINDS = MUTATIONS | {"new_project", "open", "select", "refresh", "fronts", "save", "save_in_place",
                     "export_csv", "export_step", "project_code", "techdraw", "import_json"}
READ_ONLY = {"refresh", "select"}
# Stage D: solid-wood pieces; the payload names the piece in "solid" (the cabinet selection stays in "name").
SOLID_KINDS = {"solid_create", "solid_update", "solid_delete"}
KINDS |= SOLID_KINDS
# Stage K: the kitchen room, a whole kitchen from a template, several units changed at once.
KITCHEN_KINDS = {"room_create", "room_update", "room_delete", "kitchen_create", "units_change"}
KINDS |= KITCHEN_KINDS
# Stage O1: exceptions of the selected cabinet's parts set or reset ("changes": [(role, key, value or None)]).
KINDS |= {"part_change"}
# Stage O2: the selected cabinet built again by its settings (native edits of its parts go back); 3D marks.
KINDS |= {"rebuild", "marks"}
# Stage D+: the same for the parts of the solid-wood piece named in "solid".
KINDS |= {"solid_part_change"}
# Stage BP1: bound parts; the payload names the bound part in "bound".
BOUND_KINDS = api_panel.BOUND_KINDS
KINDS |= BOUND_KINDS
# Stage BP5: an own template made again (a new project when none is open), a box of faces added.
KINDS |= api_panel.TEMPLATE_KINDS
KINDS |= api_panel.CANVAS_KINDS        # the furniture canvas
KINDS |= {"explode", "sheets"}    # the exploded view settings (one Undo step), the project's drawing sheets
KINDS |= {"assembly_note"}       # November 2026: the user's note on a page of the assembly guide
KINDS |= {"shape_sketch", "shape_take"}     # November 2026: a board's shape drawn in the Sketcher, and taken back


def _cabinet(project: dict[str, Any] | None, name: str | None) -> dict[str, Any] | None:
    if not project or not name:
        return None
    return next((c for c in project["cabinets"] if c["name"] == name), None)


def run_task(kind: str, payload: dict[str, Any], cad: Any) -> dict[str, Any]:
    if kind not in KINDS:
        raise FurnitureError(tr("Unknown panel operation."))
    environment = cad.inspect_environment()
    document = payload.get("document")
    selected = payload.get("name")
    path = payload.get("path")
    if document and document not in environment["documents"]:
        # The project was closed inside FreeCAD; read-only refreshes recover gracefully.
        if kind not in READ_ONLY:
            raise FurnitureError(tr("The project was closed in FreeCAD; open it again."))
        document, selected = None, None
    needs_document = (MUTATIONS - {"create"}) | {"save", "save_in_place", "export_step", "fronts", "export_csv",
                                                 "solid_update", "solid_delete", "project_code", "techdraw",
                                                 "room_update", "room_delete", "units_change", "part_change",
                                                 "rebuild", "marks", "solid_part_change",
                                                 "face_box_create", "face_box_update", "face_box_adopt", "explode", "sheets",
                                                 "shape_sketch", "shape_take",
                                                 "rules_project"} | BOUND_KINDS \
        | api_panel.CANVAS_KINDS
    if kind in needs_document and not document:
        raise FurnitureError(tr("Open or create a project first."))
    if kind == "new_project":
        document, selected = cad.new_project(payload.get("label", "")), None
    elif kind == "open":
        document, selected = cad.open_document(Path(path)), None
    elif kind in api_panel.KINDS:
        document, selected, solid = api_panel.run(kind, payload, cad, document, selected)
        if kind in BOUND_KINDS:
            bound, solid = solid, payload.get("solid")
    elif kind == "fronts":
        cad.set_fronts_visible(document, bool(payload["visible"]))
    elif kind == "marks":
        cad.show_marks(document, bool(payload["visible"]))
    elif kind == "save":
        path = cad.save_document(document, Path(path))
    elif kind == "save_in_place":
        path = cad.save_in_place(document)
    elif kind == "export_step":
        path = cad.export_step(document, Path(path))
    elif kind == "project_code":
        cad.set_project_code(document, str(payload.get("code", "")))
    elif kind == "import_json":
        document, selected = _import_project(payload, cad), None
    elif kind == "techdraw":
        page = cad.create_techdraw(document, payload["drawing"], payload.get("target"), payload.get("project", ""),
                                   payload.get("code", ""), payload.get("author", ""))
        path = page["label"]
    if kind in ("open", "select") and document and hasattr(cad, "upgrade_numbers"):
        cad.upgrade_numbers(document)   # E+: an older file's production numbers are frozen once
    if kind not in BOUND_KINDS:
        bound = payload.get("bound")
    project = cad.inspect_project(document) if document else None
    if project is not None and hasattr(cad, "inspect_solids"):
        project["solids"] = cad.inspect_solids(document)
    if project is not None and hasattr(cad, "inspect_room"):
        project["room"] = cad.inspect_room(document)
    if project and _cabinet(project, selected) is None:
        selected = project["cabinets"][0]["name"] if project["cabinets"] else None
    if kind == "export_csv":
        model = _cabinet(project, selected)
        code = clean_project_code(project.get("code"))
        if payload.get("scope") == "project":
            rows = from_project(project["cabinets"], project.get("worktops", ()), code)
            if project.get("bound"):                     # stage BP1
                from mobilya.services.bound import rows as bound_rows
                rows += bound_rows([m for m in project["bound"] if "error" not in m], code)
        elif payload.get("canvas"):                      # a canvas: its own boards, numbered as in the project
            from mobilya.services.bound import rows as bound_rows
            rows = bound_rows([m for m in project.get("bound", []) or [] if "error" not in m], code,
                              payload["canvas"])
        elif model is not None:
            rows = from_model(model, unit_ids(project["cabinets"], code).get(model["name"], ""))
            if project.get("bound"):                     # the bound parts placed in this cabinet
                from mobilya.services.bound import rows as bound_rows
                rows += bound_rows([m for m in project["bound"] if "error" not in m], code, model["name"])
        else:
            raise FurnitureError(tr("There is no cabinet to export."))
        path = export_csv(group_rows(rows) if payload.get("grouped") else rows, Path(path),
                          payload.get("profile", "generic"), catalog=payload.get("catalog"),
                          columns=payload.get("columns"))
    return {"kind": kind, "environment": environment, "document": document, "project": project,
            "selected": selected, "path": path, "solid": solid if kind in SOLID_KINDS else payload.get("solid"),
            "bound": bound}


def _import_project(payload: dict[str, Any], cad: Any) -> str:
    """Stage E6: rebuild an exported project in a new document; the production IDs stay the same."""
    from mobilya.services.project_json import read_project
    imported = read_project(Path(payload["path"]))
    document = cad.new_project(imported.label)
    cad.set_project_code(document, imported.code)
    names: dict[str, str] = {}          # stage BP1: production unit -> the object rebuilt for it
    for item in imported.items:
        if item.kind == "cabinet":
            name = cad.create_cabinet(document, Cabinet(**item.parameters), item.label, item.placement)["name"]
        else:
            name = cad.create_solid(document, item.parameters, item.label, item.placement)["name"]
        if item.order < 10_000:
            cad.set_production_number(document, name, item.order)
            names[("D" if item.kind == "cabinet" else "S") + str(item.order)] = name
    if imported.room and hasattr(cad, "create_room"):     # stage K
        names["room"] = cad.create_room(document, imported.room)["name"]
    for unit, label, size, placement, *mode in imported.boxes:   # stage BP5: boxes of faces (and their mode)
        names[unit] = cad.create_face_box(document, list(size), placement, label, *mode)["name"]
    for label, number, spec in imported.bound:            # stage BP1: bound to the same parts, same IDs
        name = cad.create_bound(document, spec.with_faces(names).to_json(), label, True)["name"]
        cad.set_production_number(document, name, number)
        names[f"B{number}"] = name
    return document
