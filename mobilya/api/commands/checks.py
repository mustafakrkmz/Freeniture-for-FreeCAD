"""Every check of the project at once: design warnings, holes, worktops, kitchen rules, solid wood, stale parts."""
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.solid.model import SolidFurniture
from mobilya.i18n import tr
from .. import preview
from ..registry import READ, command
from ..schemas import cabinet_spec_schema


def _properties() -> dict[str, Any]:
    return {"spec": cabinet_spec_schema("Check this cabinet specification instead of the project (nothing is "
                                        "built).")}


def _check_spec(session: Any, args: dict[str, Any]) -> None:
    if args.get("spec") is not None:
        from .common import build_cabinet
        build_cabinet({}, args["spec"])


@command("checks_run", "Run the checks",
         "The workshop checks of the whole project (or of one specification): design warnings, drilling problems, "
         "worktop joints, room and kitchen rules with their fixes, solid-wood strength checks, and parts made stale "
         "by edits in FreeCAD.", access=READ, properties=_properties, check=_check_spec)
def checks_run(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.domain.layout import worktop_issues, worktop_pieces
    from mobilya.domain.solid.checks import check_solid
    if args.get("spec") is not None:
        from .common import build_cabinet
        spec = build_cabinet({}, args["spec"])
        summary = preview.cabinet_preview(spec)
        return {"cabinets": [{"name": "", "label": "", "warnings": summary["warnings"]}],
                "count": len(summary["warnings"])}
    session.require_document()
    cabinets = session.cabinets()
    result: dict[str, Any] = {"cabinets": [], "solids": [], "worktops": [], "kitchen": [], "stale": [],
                              "errors": list((session.project() or {}).get("errors", []))}
    for model in cabinets:
        spec = Cabinet.of(model["parameters"])
        summary = {"warnings": preview.warnings(spec)}
        # The design warnings include the drilling problems (drill_<code>), as in the panel.
        result["cabinets"].append({"name": model["name"], "label": model.get("label", ""),
                                   "warnings": summary["warnings"]})
        for key, text in (("holes", tr("The 3D holes are out of date")),
                          ("fittings", tr("The 3D handles, latches or legs are out of date"))):
            if model.get(key, {}).get("stale"):
                result["stale"].append({"name": model["name"], "label": model.get("label", ""), "what": key,
                                        "message": text})
    if (session.project() or {}).get("worktops_stale"):
        result["stale"].append({"name": "Worktops", "label": tr("Worktops"), "what": "worktops",
                                "message": tr("The worktops are out of date (a cabinet was changed in FreeCAD). Select "
                                              "a base cabinet and press 'Apply changes'.")})
    room = (session.project() or {}).get("room")
    if room and room.get("stale"):
        result["stale"].append({"name": room.get("name", ""), "label": room.get("label", ""), "what": "room",
                                "message": tr("The room is out of date")})
    for label, code, message in worktop_issues(worktop_pieces(cabinets)) if cabinets else []:
        result["worktops"].append({"piece": label, "code": code, "message": message})
    if cabinets or session.room() is not None:
        result["kitchen"] = preview.kitchen_findings(session, cabinets)
    for model in session.solids():
        spec = SolidFurniture(**model["parameters"])
        warnings = check_solid(spec, session.catalog.species_for(spec.species), session.catalog.woods(spec))
        result["solids"].append({"name": model["name"], "label": model.get("label", ""),
                                 "warnings": [{"code": w.code, "message": w.message} for w in warnings]})
        if model.get("stale"):
            result["stale"].append({"name": model["name"], "label": model.get("label", ""), "what": "solid",
                                    "message": tr("The piece is out of date")})
    bound = [m for m in (session.project() or {}).get("bound", []) or []]
    if bound:                                   # stage BP1: orphans, parts that cannot be built, overlaps
        result["bound_parts"] = []
        for model in bound:
            if "error" in model:
                warnings = [{"code": "bound_error", "message": model["error"]}]
            else:
                warnings = [{"code": "bound_orphan", "message": line} for line in model.get("orphans", [])]
                warnings += [{"code": "bound_error", "message": line} for line in model.get("problems", [])]
                warnings += [{"code": "bound_overlap", "message": line} for line in model.get("warnings", [])]
                # Stage BP3: joints that could not be made (they would meet a hole, the rule does not fit).
                warnings += [{"code": "bound_joint", "message": line}
                             for line in (model.get("joints") or {}).get("problems", [])]
            result["bound_parts"].append({"name": model["name"], "label": model.get("label", ""),
                                          "warnings": warnings})
            if model.get("stale"):
                result["stale"].append({"name": model["name"], "label": model.get("label", ""), "what": "bound",
                                        "message": tr("The model differs from the faces (changed in FreeCAD): "
                                                      "press ↻ Update.")})
    result["count"] = (sum(len(c["warnings"]) for c in result["cabinets"])
                       + sum(len(s["warnings"]) for s in result["solids"]) + len(result["worktops"])
                       + len(result["kitchen"]) + len(result["stale"]) + len(result["errors"])
                       + sum(len(b["warnings"]) for b in result.get("bound_parts", [])))
    return result
