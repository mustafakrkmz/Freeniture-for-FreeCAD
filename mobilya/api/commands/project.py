"""Projects (FreeCAD documents): new, open, choose, describe, save, project code, Undo and Redo."""
from mobilya.services.sheets import Sheets
from pathlib import Path
from typing import Any

from mobilya.i18n import tr
from .. import files, preview
from ..registry import EXPORT, MODEL, READ, ApiError, command
from ..schemas import overwrite_schema, path_schema


@command("project_new", "Create a new project",
         "Opens a new, empty FreeCAD document for a project; the following commands work on it.",
         access=MODEL, dry_run=False,
         properties=lambda: {"label": {"type": "string", "maxLength": 120, "description": tr("Project name")},
                             "code": {"type": "string", "description": tr(
                                 "Project code at the start of every part ID (e.g. M1); default M1.")}})
def project_new(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    cad = session.require_cad()
    document = cad.new_project(args.get("label", ""))
    session.document = document
    code = cad.set_project_code(document, args["code"]) if args.get("code") else None
    return {"document": document, "code": code}


@command("project_open", "Open a project",
         "Opens a saved project (.FCStd) and works on it; older files get their production numbers frozen, as in "
         "the panel.", access=MODEL, dry_run=False,
         properties=lambda: {"path": path_schema(".FCStd")}, required=("path",))
def project_open(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    cad = session.require_cad()
    path = files.resolve(session, args["path"])
    document = cad.open_document(Path(path))
    session.document = document
    if hasattr(cad, "upgrade_numbers"):
        cad.upgrade_numbers(document)
    return {"document": document, "path": str(path)}


@command("project_list", "List the open projects",
         "The documents open in FreeCAD, with the one the commands work on.", access=READ)
def project_list(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    cad = session.require_cad()
    documents = []
    for name in cad.inspect_environment()["documents"]:
        info = cad.document_info(name) if hasattr(cad, "document_info") else {"document": name}
        documents.append({**info, "current": name == session.document})
    return {"documents": documents, "current": session.document}


@command("project_select", "Work on another open project",
         "Chooses which open FreeCAD document the following commands work on.", access=READ,
         properties=lambda: {"document": {"type": "string", "minLength": 1, "description": tr(
             "Internal name of the document (from project_list).")}}, required=("document",))
def project_select(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    cad = session.require_cad()
    if args["document"] not in cad.inspect_environment()["documents"]:
        raise ApiError(tr("The project was closed in FreeCAD; open it again."), "not_found")
    session.document = args["document"]
    session.changed()
    return {"document": session.document}


@command("project_describe", "Describe the project",
         "Everything in the project: units, every cabinet and solid-wood piece with its parameters, position, "
         "production ID and parts (stable roles, sizes, materials), the worktops, the room and what is out of date.",
         access=READ, needs_document=True,
         properties=lambda: {"parts": {"type": "boolean", "default": True, "description": tr(
             "Also list every part of every unit.")},
             "checks": {"type": "boolean", "default": False, "description": tr(
                 "Also run every check (as checks_run).")},
             "brief": {"type": "boolean", "default": False, "description": tr(
                 "Only the parameters that differ from a plain cabinet's (short, for an assistant).")}})
def project_describe(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    project = session.project() or {}
    detail = args.get("parts", True)
    units = preview.project_units(session)
    pieces = preview.piece_ids(session)
    cabinets = [preview.cabinet_entry(model, units.get(model["name"], ""), detail) for model in session.cabinets()]
    if args.get("brief"):
        from dataclasses import asdict
        from mobilya.domain.cabinet import Cabinet
        plain = asdict(Cabinet())
        for entry in cabinets:
            entry["parameters"] = {k: v for k, v in entry.get("parameters", {}).items()
                                   if k not in plain or plain[k] != v}
    solids = []
    for model in session.solids():
        entry = {"name": model["name"], "label": model.get("label", ""), "unit_id": pieces.get(model["name"], ""),
                 "parameters": model.get("parameters", {}), "placement": model.get("placement", {}),
                 "part_count": model.get("part_count", 0), "stale": bool(model.get("stale"))}
        if detail:
            entry["parts"] = [{"role": p.get("role"), "name": p.get("label"), "group": p.get("group")}
                              for p in model.get("parts", [])]
        solids.append(entry)
    room = project.get("room")
    result = {"units": {"length": "mm", "angle": "degree"}, "document": session.document,
            "label": project.get("label", ""), "file": project.get("file", ""), "code": session.code(),
            "next_ids": {"cabinet": preview.next_unit_id(session), "solid": preview.next_piece_id(session)},
            "cabinets": cabinets, "solids": solids,
            "worktops": [{"role": w.get("role"), "label": w.get("label"), "size": w.get("size_mm"),
                          "material": w.get("material"), "cabinets": w.get("cabinets", [])}
                         for w in project.get("worktops", [])],
            "worktops_stale": bool(project.get("worktops_stale")),
            "room": None if not room else {"spec": room.get("spec"), "stale": bool(room.get("stale"))},
            "errors": project.get("errors", []) + [{"name": m["name"], "label": m.get("label", ""),
                                                    "error": m["error"]}
                                                   for m in project.get("solids", []) if "error" in m],
            "counts": {"cabinets": len(cabinets), "solids": len(solids),
                       "parts": sum(c["part_count"] for c in cabinets) + sum(s["part_count"] for s in solids)}}
    if project.get("bound"):            # stage BP1: only projects with bound parts list them
        from .bound import entry, next_unit
        from mobilya.services.bound import unit_ids
        models = project["bound"]
        units = unit_ids([m for m in models if "error" not in m], session.code())
        result["bound_parts"] = [entry(session, m, units) for m in models]
        result["next_ids"]["bound"] = next_unit(session)
        result["counts"]["bound_parts"] = len(models)
        result["counts"]["parts"] += sum(len(m.get("copies", ())) for m in models)
    if project.get("face_boxes"):       # stage BP5: only projects with boxes of faces list them
        result["face_boxes"] = [{"name": b["name"], "label": b.get("label", ""), "size": b["size"],
                                 "placement": b["placement"]} for b in project["face_boxes"]]
    if args.get("checks"):
        from .checks import checks_run
        result["checks"] = checks_run(session, {}, False)
    return result


@command("project_save", "Save the project",
         "Saves the project as .FCStd: in its own file, or to a new path (an existing file is replaced only with "
         "overwrite, the old one kept as .bak).", access=EXPORT, needs_document=True,
         properties=lambda: {"path": path_schema(".FCStd"), "overwrite": overwrite_schema()})
def project_save(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    cad = session.cad
    if not args.get("path"):
        file = (session.project() or {}).get("file")
        if not file:
            raise ApiError(tr("The project has not been saved yet; use Save As."), "invalid_arguments")
        if dry_run:
            return {"path": file, "exists": True, "backup": None}
        return {"path": cad.save_in_place(session.document)}
    target = files.resolve(session, args["path"], (".fcstd",))
    if target.suffix != ".FCStd":
        target = target.with_suffix(".FCStd")
    if dry_run:
        return files.plan(target, bool(args.get("overwrite")))
    target.parent.mkdir(parents=True, exist_ok=True)
    path, backup = files.write(target, bool(args.get("overwrite")),
                               lambda p: cad.save_document(session.document, p))
    return {"path": path, "backup": backup}


@command("project_set_code", "Set the project code",
         "The code at the start of every part ID (e.g. M1 in M1-D3-07), stored in the project file.",
         access=MODEL, needs_document=True,
         properties=lambda: {"code": {"type": "string", "description": tr("Project code (letters and digits).")}},
         required=("code",))
def project_set_code(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.domain.production import clean_project_code
    if dry_run:
        return {"code": clean_project_code(args["code"])}
    return {"code": session.cad.set_project_code(session.document, args["code"])}


@command("drawing_sheets", "Drawing sheets of the project",
         "Stores the project's technical drawing sheets: each a paper (A4–A0, landscape or portrait) with its title "
         "block and the views placed on it (a cabinet's front, side or top view, a section taken from one of them, a "
         "detail taken from any view or section), every view where it stands on the paper and at its scale. Every cut "
         "board of a section is hatched by its material. Kept in the project file.",
         access=MODEL, needs_document=True, required=("sheets",),
         check=lambda session, args: Sheets.from_json(args["sheets"]),
         properties=lambda: {"sheets": {"type": ["object", "string"], "description": tr(
             "sheets: a list, each with id, name, paper (A4, A3, A2, A1 or A0), orientation (landscape or portrait), "
             "fields (product, code, drawn, checked, note) and views: a list, each with id, kind (front, side, top, "
             "section or detail), cabinet (internal name), x and y (its centre on the paper, mm from the top left), "
             "scale (0.1 = 1:10, 2 = 2:1); a section also source (a front, side or top view's id), axis (X, Y or Z), "
             "at (mm), look (1 or -1) and label; a detail also source, centre [u, v] and radius (mm in the source) and "
             "label.")}},
         examples=({"sheets": {"sheets": [{"id": "P1", "name": "Pafta 1", "paper": "A3", "orientation": "landscape",
                                           "views": [{"id": "V1", "kind": "front", "cabinet": "Cabinet", "x": 80,
                                                      "y": 130, "scale": 0.1},
                                                     {"id": "V2", "kind": "section", "cabinet": "Cabinet", "x": 170,
                                                      "y": 130, "scale": 0.1, "source": "V1", "axis": "X",
                                                      "at": 300, "look": -1, "label": "A"}]}]}},))
def drawing_sheets(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    sheets = Sheets.from_json(args["sheets"])
    if dry_run:
        return {"sheets": sheets.to_json()}
    text = session.require_cad().set_drawing_sheets(session.document, sheets.text())
    session.changed()
    return {"document": session.document, "sheets": len(Sheets.read(text).sheets)}


@command("assembly_note", "A note of your own in the assembly guide",
         "Puts the user's own note on one page of a cabinet's assembly guide: the cover (page 'cover'), the parts "
         "list ('parts') or a step (its mark: '1', '2', 'D1' …, as the guide numbers them). The PDF prints it on that "
         "page. An empty text takes the note away. Kept in the project file; the model does not change.",
         access=MODEL, needs_document=True, required=("name", "page", "text"),
         check=lambda session, args: _check_note(session, args),
         properties=lambda: {"name": {"type": "string", "minLength": 1, "description": tr(
                                 "The cabinet (FreeCAD name).")},
                             "page": {"type": "string", "description": tr(
                                 "cover, parts, or a step's mark (1, 2, D1 …).")},
                             "text": {"type": "string", "description": tr("The note; \"\" takes it away.")}},
         examples=({"name": "Cabinet", "page": "3", "text": "Kapakları takmadan önce menteşe ayarını kontrol edin."},))
def assembly_note(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services import assembly_notes as notes_
    notes = notes_.with_note(notes_.read((session.project() or {}).get("assembly_notes", "")), args["name"],
                             args["page"], args.get("text", ""))
    if dry_run:
        return {"notes": notes.get(args["name"], {})}
    text = session.require_cad().set_assembly_notes(session.document, notes_.text(notes))
    session.changed()
    return {"document": session.document, "name": args["name"],
            "notes": notes_.read(text).get(args["name"], {})}


def _check_note(session: Any, args: dict[str, Any]) -> None:
    from mobilya.services import assembly_notes as notes_
    names = {m["name"] for m in (session.project() or {}).get("cabinets", [])}
    if args["name"] not in names:
        raise ValueError(tr("There is no cabinet named {name}.", name=args["name"]))
    notes_.with_note({}, args["name"], args["page"], args.get("text", ""))


def _rule_scope() -> dict[str, Any]:
    return {"set": {"type": "string", "minLength": 1, "description": tr("The key of the production rule set.")},
            "names": {"type": "array", "items": {"type": "string"}, "description": tr(
                "Only these cabinets (FreeCAD names); default: every cabinet and bound part.")},
            "roles": {"type": "array", "items": {"type": "string"}, "description": tr(
                "Only these parts of them (roles; \"\" = the cabinet itself).")}}


def _rule_plan(session: Any, args: dict[str, Any]):
    from mobilya.services import bound_joints, production_rules
    library = production_rules.load(session.settings.data_dir)
    return production_rules.plan(session.project(), library, args["set"], args.get("names"), args.get("roles"),
                                 joint_sets=bound_joints.library(session.settings.data_dir))


def _proposals(found) -> list[dict[str, Any]]:
    from mobilya.services.production_rules import status_text
    return [{"unit": p.unit, "part": p.part, "role": p.role, "key": p.key, "current": p.current,
             "proposed": p.proposed, "rule": p.rule, "rule_name": p.rule_name, "status": p.status,
             "status_text": status_text(p), "reason": p.reason, "source": p.source} for p in found.proposals]


@command("rules_list", "Production rules",
         "The workshop's production rules and rule sets (the shipped ones when it has none) and the project's own set.",
         access=READ)
def rules_list(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services import production_rules
    library = production_rules.load(session.settings.data_dir)
    own = production_rules.project_library(session.project()) if session.document else None
    return {"rules": [{**r.to_json(), "text": r.text()} for r in library.rules],
            "sets": [s.to_json() for s in library.sets], "project": own.sets[0].to_json() if own else None}


@command("rules_preview", "Preview a production rule set",
         "What applying a rule set would change: every part a rule matches, its value now and the new one, what is "
         "kept (a part's own setting), the conflicts and what cannot be applied, with the reason. Changes nothing.",
         access=READ, needs_document=True, required=("set",), properties=_rule_scope,
         examples=({"set": "standard_board"},))
def rules_preview(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    found = _rule_plan(session, args)
    return {"set": found.stamp, "proposals": _proposals(found), "cabinets": [u["name"] for u in found.units],
            "bound_parts": [b["name"] for b in found.bound], "notes": found.notes}


@command("rules_apply", "Apply a production rule set",
         "Applies a rule set as its preview shows it: the cabinets change in one Undo step (each bound part in one of "
         "its own); conflicts, parts with their own settings and values that cannot be built are left as they are. "
         "Applying it again changes nothing.",
         access=MODEL, undo_steps=1, needs_document=True, required=("set",), properties=_rule_scope,
         examples=({"set": "standard_board"},))
def rules_apply(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.production_rules import TITLE
    found = _rule_plan(session, args)
    if dry_run or found.empty:
        return {"set": found.stamp, "proposals": _proposals(found), "changed": False}
    cad = session.require_cad()
    if found.units:
        cad.change_units(session.document, found.units, TITLE)
    for item in found.bound:
        cad.update_bound(session.document, item["name"], item["spec"])
    session.changed()
    return {"set": found.stamp, "proposals": _proposals(found), "changed": True,
            "cabinets": [u["name"] for u in found.units], "bound_parts": [b["name"] for b in found.bound]}


@command("rules_project", "The project's own production rules",
         "Keeps a copy of a rule set (with its rules) in the project: its rules come before the chosen set's when a set "
         "is applied, and travel with the file. An empty set key takes them away. No Undo step (project metadata).",
         access=MODEL, needs_document=True, required=("set",),
         properties=lambda: {"set": {"type": "string", "description": tr("The key of the set; \"\" = none.")}},
         examples=({"set": "kitchen"},))
def rules_project(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services import production_rules
    text = ""
    if args["set"]:
        library = production_rules.load(session.settings.data_dir)
        if library.set(args["set"]) is None:
            raise ApiError(tr("Rule set not found: {key}", key=args["set"]), "not_found")
        text = production_rules.project_text(library, args["set"])
    if dry_run:
        return {"set": args["set"]}
    session.cad.set_production_rules(session.document, text)
    session.changed()
    return {"set": args["set"]}


@command("model_undo", "Undo the last change",
         "FreeCAD's Undo of the last Freeniture change (refused when the last step is not Freeniture's).",
         access=MODEL, needs_document=True)
def model_undo(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if dry_run:
        return session.cad.history(session.document)
    return {"undone": session.cad.undo(session.document)}


@command("model_redo", "Redo the last undone change",
         "FreeCAD's Redo of the last undone Freeniture change.", access=MODEL, needs_document=True)
def model_redo(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if dry_run:
        return session.cad.history(session.document)
    return {"redone": session.cad.redo(session.document)}


@command("view_fronts", "Show or hide the fronts",
         "Shows or hides the doors and drawer fronts in the 3D view to see inside (view only, no Undo step).",
         access=MODEL, needs_document=True, dry_run=False,
         properties=lambda: {"visible": {"type": "boolean", "description": tr("Show the fronts.")}},
         required=("visible",))
def view_fronts(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return {"fronts": session.cad.set_fronts_visible(session.document, bool(args["visible"]))}


@command("view_xray", "X-Ray on or off",
         "See through the furniture in the 3D view: X-Ray makes every part about 75 % transparent; Smart X-Ray (smart: "
         "true) only the parts between the camera and the selected part. The same as the X-Ray buttons; view only, no "
         "Undo step, nothing of the model changes.",
         access=MODEL, needs_document=True, dry_run=False,
         properties=lambda: {"on": {"type": "boolean", "description": tr("X-Ray on (true) or off (false).")},
                             "smart": {"type": "boolean", "description": tr(
                                 "Smart X-Ray: only the parts in front of the selected part (default false).")}},
         required=("on",), examples=({"on": True}, {"on": True, "smart": True}))
def view_xray(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    smart = bool(args.get("smart", False))
    on = session.cad.set_xray(session.document, bool(args["on"]), smart)
    return {"smart_xray" if smart else "xray": bool(on)}
