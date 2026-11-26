"""What a command would build, worked out from the domain alone (dry runs, descriptions, checks).

Every function here is pure Python and reads the project only through the session (no change, no
transaction): parts with their production IDs, design warnings, drilling summary, hardware, kitchen
findings, placement. The same functions describe a cabinet that is already in the model.
"""
from dataclasses import asdict
from typing import Any, Iterable

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.checks import check
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.hardware import hardware
from mobilya.domain.production import (
    SOLID_UNIT, fixed_numbers, next_cabinet_code, piece_codes, production_id,
)
from mobilya.services.cutlist import from_model, spec_rows, unit_ids

INFORMATION = ("pin_moved", "skipped", "confirmat_partition")   # drilling notes the panel shows with ℹ


def _round(values: Iterable[float]) -> list[float]:
    return [round(float(v), 3) for v in values]


def warnings(spec: Cabinet) -> list[dict[str, str]]:
    return [{"code": w.code, "message": w.message} for w in check(spec)]


def cabinet_parts(spec: Cabinet, label: str = "", unit_id: str = "", model: dict[str, Any] | None = None
                  ) -> list[dict[str, Any]]:
    """Every part: stable role, name, group, material, finished and saw size, position, production ID."""
    rows = {row.role: row for row in (from_model(model, unit_id) if model else spec_rows(spec, label, unit_id))}
    parts = []
    for part in spec.parts():
        row = rows.get(part.role)
        item = {"role": part.role, "name": part.display_name, "group": part.group, "material": part.material,
                "size": _round(part.size), "position": _round(part.position), "thickness_axis": part.thickness_axis,
                "bay": part.bay}
        if row is not None:
            item.update(part_id=row.part_id, cut_length=round(row.cut_length, 3), cut_width=round(row.cut_width, 3),
                        thickness=round(row.thickness, 3), grain=row.grain or "none", holes=row.holes)
        parts.append(item)
    return parts


def cabinet_preview(spec: Cabinet, label: str = "", unit_id: str = "", elevation: float = 0.0,
                    model: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parts, warnings, holes and hardware of one cabinet (from the domain; ``model`` = as built)."""
    plan = drilling_plan(spec, elevation)
    return {"parameters": asdict(spec), "unit_id": unit_id, "label": label,
            "part_count": len(spec.parts()), "parts": cabinet_parts(spec, label, unit_id, model),
            "warnings": warnings(spec),
            "drilling": {"holes": len(plan.holes), "drilled_parts": len(plan.roles()),
                         "notes": [i.message for i in plan.issues if i.code in INFORMATION],
                         "issues": [{"code": i.code, "message": i.message, "part": i.role}
                                    for i in plan.issues if i.code not in INFORMATION]},
            "hardware": [{"key": h.key, "name": h.name, "quantity": h.quantity, "unit": h.unit}
                         for h in hardware(spec)]}


def next_unit_id(session: Any) -> str:
    """The production ID the next cabinet gets (the panel's rule: the document's counter first)."""
    cabinets = session.cabinets()
    code = session.code()
    following = (session.project() or {}).get("next_numbers", {}).get("D")
    if following:
        return production_id(code, f"D{following}", "")
    return production_id(code, next_cabinet_code([c.get("name", "") for c in cabinets], fixed_numbers(cabinets)), "")


def next_piece_id(session: Any) -> str:
    pieces = session.solids()
    codes = piece_codes([m.get("name", "") for m in pieces], fixed_numbers(pieces))
    following = (session.project() or {}).get("next_numbers", {}).get(SOLID_UNIT)
    numbers = [int(code[len(SOLID_UNIT):]) for code in codes.values()]
    return production_id(session.code(), f"{SOLID_UNIT}{following or max(numbers, default=0) + 1}", "")


def piece_ids(session: Any) -> dict[str, str]:
    pieces = session.solids()
    codes = piece_codes([m.get("name", "") for m in pieces], fixed_numbers(pieces))
    return {name: production_id(session.code(), code, "") for name, code in codes.items()}


def auto_placement(session: Any, spec: Cabinet, elevation: float, wall: Any = "auto", offset: float | None = None,
                   other_wall: bool = False, skip: str | None = None) -> dict[str, float]:
    """Where the panel puts a new cabinet: against a wall of the room, or at the end of its run."""
    from mobilya.services.kitchen import placement_for
    from mobilya.services.project import next_position
    others = [c for c in session.cabinets() if c.get("name") != skip]
    room = session.room()
    if room is not None and wall != "free":
        return placement_for(room, others, spec, elevation, None if wall in (None, "auto") else int(wall), offset)
    return next_position(others, spec, elevation, other_wall)


def kitchen_findings(session: Any, models: list[dict[str, Any]], room: Any = "project") -> list[dict[str, Any]]:
    """Room and kitchen checks with their fixes (the Room tab's list)."""
    from mobilya.services.kitchen import findings
    room = session.room() if room == "project" else room
    return [finding_data(f) for f in findings(room, models, session.catalog.appliances)]


def finding_data(finding: Any) -> dict[str, Any]:
    return {"code": finding.code, "message": finding.message, "subject": finding.subject,
            "fixable": finding.fixable,
            "changes": [{"unit": c.unit, "field": c.field, "value": c.value, "shift": c.shift} for c in finding.changes]}


def model_of(name: str, label: str, spec: Cabinet, placement: dict[str, float]) -> dict[str, Any]:
    """A planned cabinet shaped like an inspected one (for layout and kitchen checks)."""
    parts = [{"valid": True, "solid_count": 1, "thickness_axis": p.thickness_axis, "size_mm": list(p.size),
              "label": p.name, "role": p.role, "material": p.material} for p in spec.parts()]
    return {"name": name, "label": label, "parameters": asdict(spec), "placement": dict(placement), "parts": parts,
            "part_count": len(parts)}


def cabinet_entry(model: dict[str, Any], unit_id: str, detail: bool = True) -> dict[str, Any]:
    """One cabinet of the project as ``project_describe`` lists it."""
    spec = Cabinet.of(model["parameters"])
    entry = {"name": model["name"], "label": model.get("label", ""), "unit_id": unit_id,
             "parameters": model["parameters"], "placement": model.get("placement", {}),
             "part_count": model.get("part_count", 0), "size": _round((spec.width, spec.height, spec.depth)),
             "holes_stale": bool(model.get("holes", {}).get("stale")),
             "fittings_stale": bool(model.get("fittings", {}).get("stale"))}
    if detail:
        entry["parts"] = cabinet_parts(spec, model.get("label", ""), unit_id, model)
    return entry


def solid_preview(spec: Any, species: Any, label: str = "", unit_id: str = "", others: dict | None = None
                  ) -> dict[str, Any]:
    from mobilya.domain.solid.checks import check_solid
    from mobilya.domain.solid.stock import joint_summary, solid_hardware, stock_rows
    rows = stock_rows(spec, label, unit_id)
    return {"parameters": asdict(spec), "unit_id": unit_id, "label": label,
            "part_count": len(spec.assembly().parts), "outer_size": _round(spec.outer_size),
            "parts": [{"role": r.role, "name": r.part_name, "group": r.group, "species": r.species,
                       "quantity": r.quantity, "part_id": r.part_id, "net": _round(r.net), "rough": _round(r.rough),
                       "note": r.note} for r in rows],
            "joints": [{"kind": kind, "description": text, "count": count}
                       for text, count, kind in joint_summary(spec.joints())],
            "warnings": [{"code": w.code, "message": w.message} for w in check_solid(spec, species, others)],
            "hardware": [{"key": h.key, "name": h.name, "quantity": h.quantity, "unit": h.unit}
                         for h in solid_hardware(spec)]}


def project_units(session: Any) -> dict[str, str]:
    return unit_ids(session.cabinets(), session.code())
