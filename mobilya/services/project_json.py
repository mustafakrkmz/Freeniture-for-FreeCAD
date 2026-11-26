"""Open project data (stage E6): the whole project as documented JSON, and back.

The export holds everything another program needs to produce the furniture: every cabinet and
solid-wood piece with its parameters and placement, every part with its production ID, finished
and saw sizes, material, edge bands per edge, grain, holes and grooves (in the face coordinates of
the drilling plan and the CNC files), the worktop boards with their cut-outs, the hardware, the
material cost, labour and quote, and the schema version. ``mobilya/data/project.schema.json``
describes it (JSON Schema 2020-12) and every export is checked against it before it is written.

The import reads the parameters back (anything else in the file is information) and rebuilds the
project in a new FreeCAD document in the original order, so the production IDs stay the same.
Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import asdict, dataclass, fields
from datetime import datetime
import json
from pathlib import Path
import re
from typing import Any, Iterable

from mobilya import __version__ as VERSION
from mobilya.domain.cabinet import LEGACY_DEFAULTS, Cabinet
from mobilya.domain.drilling import model_plan
from mobilya.domain.production import (
    DEFAULT_PROJECT_CODE, clean_project_code, fixed_numbers, piece_codes, production_id,
)
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import json_schema
from mobilya.services.cutlist import EDGE_NAMES, band_edges, from_model, unit_ids

SCHEMA_VERSION = "1.1"
# Cabinet fields added in 1.1 (October 2026): a 1.0 file was written with what they meant then.
ADDED_IN_1_1 = ("shelf_inset", "top_mount")
FORMAT = "mobilya-project"
SCHEMA_PATH = Path(__file__).resolve().parents[1] / "data" / "project.schema.json"


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _number(value: float) -> float:
    return round(float(value), 3)


def _plain(values: dict[str, Any]) -> dict[str, Any]:
    """Parameters as JSON values (tuples become lists; stage F: also inside a hardware system's copy)."""
    return {k: list(v) if isinstance(v, tuple) else _deep(v) if isinstance(v, dict) else v for k, v in values.items()}


def _deep(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _deep(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_deep(v) for v in value]
    return value


# Stage K fields (and the stage O1 part exceptions) are written only when a unit uses them, so other projects
# export exactly as before.
KITCHEN_FIELDS = ("unit_type", "appliance", "appliance_size", "niche_heights", "niche_bottom", "niche_front",
                  "niche_split", "niche_appliances", "cutout_appliance",
                  # Stage K+: decor end panels and worktop overhangs (also written only when used).
                  "end_panel_left", "end_panel_right", "end_panel_back", "worktop_back_overhang",
                  "worktop_end_overhang", "duct_diameter",
                  "overrides",
                  # Stage F: the copy of a supplier hinge or runner system (only when the cabinet has one).
                  "hinge_system", "runner_system", "box_height", "box_load", "box_colour",
                  # October 2026: sliding doors (and a maker's sliding system), interior fittings, CNC fronts.
                  "door_system", "sliding_system", "sliding_overlap", "sliding_pull", "sliding_soft_close",
                  "sliding_maker", "gap_fittings", "corner_fitting", "front_design",
                  # November 2026: the shelf layouts of the bays; the bent edges and their kerfs.
                  "shelf_layouts", "bends", "kerf_width", "kerf_pitch", "kerf_skin",
                  # November 2026: the gaps split further and the shelves kept fixed for their uprights.
                  "splits", "fixed_shelves", "space_doors", "space_drawers",
                  # October 2026: the copy of the workshop's own connector; the back's sizes; the top's overhangs.
                  "own_connector", "back_groove_setback", "back_groove_depth", "back_rabbet_depth",
                  "top_front_overhang", "top_left_overhang", "top_right_overhang",
                  # November 2026: the bottom under the sides and its overhangs.
                  "bottom_mount", "bottom_front_overhang", "bottom_left_overhang", "bottom_right_overhang",
                  # November 2026: the hinges' distance from the door ends.
                  "hinge_end",
                  # November 2026: the legs' model, size and colours, a back plinth and plinth supports.
                  "leg_model", "leg_top", "leg_bottom", "leg_colour", "leg_accent", "leg_inset", "leg_edge", "leg_rods",
                  "plinth_back",
                  "plinth_back_setback", "plinth_supports", "plinth_support_positions",
                  # A hung cabinet (it follows the placement).
                  "hung",
                  # November 2026: tables, desks, benches and beds.
                  "body", "back_rail_height", "front_rail_height", "headboard_height", "top_back_overhang",
                  # November 2026: full 32 mm pin rows.
                  "shelf_pin_line", "pin_line_bottom", "pin_line_top",
                  # November 2026: a round or elliptic worktop cut-out; the decor panels' own thickness.
                  "cutout_shape", "end_panel_thickness")


def _cabinet_parameters(values: dict[str, Any]) -> dict[str, Any]:
    defaults = Cabinet()
    return {k: v for k, v in values.items() if k not in KITCHEN_FIELDS or v != getattr(defaults, k)}


# ---------------------------------------------------------------------------------------------- export
def _cabinet_parts(model: dict[str, Any], unit: str) -> list[dict[str, Any]]:
    spec = Cabinet.of(model["parameters"])
    plan = model_plan(model, spec)                  # stage BP3: with the holes of bound parts' joints
    rows = {row.role: row for row in from_model(model, unit)}
    parts = []
    for part in spec.parts():
        row = rows.get(part.role)
        if row is None:
            continue
        holes, grooves, profiles = [], [], []
        for view in plan.face_views(part.role) if part.role in plan.roles() else []:
            for u, v, hole in view.points:
                holes.append({"face": view.face, "x": _number(u), "y": _number(v), "diameter": _number(hole.diameter),
                              "depth": _number(hole.depth), "through": hole.through, "purpose": hole.purpose,
                              "counter_diameter": _number(hole.counter_diameter),
                              "counter_depth": _number(hole.counter_depth), "angled": hole.angled})
            for u0, v0, u1, v1, groove in view.grooves:
                grooves.append({"face": view.face, "x0": _number(u0), "y0": _number(v0), "x1": _number(u1),
                                "y1": _number(v1), "width": _number(groove.width), "depth": _number(groove.depth)})
            for u0, v0, u1, v1, item in view.profiles:
                profiles.append({"face": view.face, "edge": item.edge, "kind": item.kind, "size": _number(item.size),
                                 "x0": _number(u0), "y0": _number(v0), "x1": _number(u1), "y1": _number(v1)})
        edges = {name: _number(row.band_thickness) if banded else 0.0
                 for name, banded in zip(EDGE_NAMES, band_edges(row))}
        parts.append({"id": row.part_id, "role": part.role, "name": row.part_name, "group": part.group,
                      "material": row.material, "length": _number(row.length), "width": _number(row.width),
                      "thickness": _number(row.thickness), "cut_length": _number(row.cut_length),
                      "cut_width": _number(row.cut_width), "grain": row.grain or "none", "edges": edges,
                      "holes": holes, "grooves": grooves, **({"profiles": profiles} if profiles else {})})
    return parts


def _solid_values(values: dict[str, Any]) -> dict[str, Any]:
    """D+: the part exceptions as {role, key, value} objects (the inspected model may carry native lines)."""
    if not values.get("overrides"):
        return values
    from dataclasses import asdict as _asdict
    from mobilya.domain.solid.model import SolidFurniture
    return {**values, "overrides": [_asdict(o) for o in SolidFurniture(**values).overrides]}


def _solid_parts(spec: Any, unit: str, label: str) -> list[dict[str, Any]]:
    from mobilya.domain.solid.stock import stock_rows
    parts = []
    for row in stock_rows(spec, label, unit):
        net, rough = row.net, row.rough
        parts.append({"id": row.part_id, "role": row.role, "name": row.part_name, "group": row.group,
                      "species": row.species, "quantity": row.quantity,
                      "net": {"length": _number(net[0]), "width": _number(net[1]), "thickness": _number(net[2])},
                      "rough": {"length": _number(rough[0]), "width": _number(rough[1]),
                                "thickness": _number(rough[2])}, "grain": "length", "note": row.note})
    return parts


def export_data(project: dict[str, Any], analysis: Any = None, catalog: Any = None, solids: Iterable = (),
                labour: dict[str, Any] | None = None, quote: dict[str, Any] | None = None) -> dict[str, Any]:
    """The project as a JSON-ready dict (see the schema). ``solids`` are the inspected solid-wood models."""
    from mobilya.domain.hardware import hardware
    from mobilya.domain.layout import worktop_pieces
    from mobilya.domain.solid.model import SolidFurniture
    from mobilya.domain.solid.stock import joint_summary, solid_hardware
    code = clean_project_code(project.get("code") or DEFAULT_PROJECT_CODE)
    cabinets = list(project.get("cabinets", []))
    units = unit_ids(cabinets, code)
    data: dict[str, Any] = {
        "format": FORMAT, "schema_version": SCHEMA_VERSION,
        "generator": {"name": "FreeCAD Freeniture", "version": VERSION},
        "created": datetime.now().isoformat(timespec="seconds"), "units": "mm",
        "project": {"label": project.get("label", ""), "code": code,
                    "currency": getattr(catalog, "currency", "") if catalog else ""},
        "cabinets": [], "worktops": [], "solid_pieces": [], "hardware": [],
    }
    for model in cabinets:
        unit = units.get(model.get("name", ""), "")
        spec = Cabinet.of(model["parameters"])
        data["cabinets"].append({
            "id": unit, "name": model.get("name", ""), "label": model.get("label", ""),
            "placement": {k: _number(model.get("placement", {}).get(k, 0.0)) for k in ("x", "y", "z", "rotation")},
            "parameters": _plain(_cabinet_parameters(model["parameters"])), "parts": _cabinet_parts(model, unit),
            "hardware": [{"key": h.key, "name": h.name, "quantity": h.quantity, "unit": h.unit} for h in hardware(spec)],
        })
    for piece in worktop_pieces(cabinets):
        from mobilya.domain.production import worktop_id
        item = {
            "id": worktop_id(code, piece.role), "role": piece.role, "label": piece.label, "material": piece.material,
            "length": _number(piece.length), "width": _number(piece.width), "thickness": _number(piece.thickness),
            "axis": "X" if piece.framed else piece.axis,     # K+: a framed board runs along its own X
            "position": {"x": _number(piece.x0), "y": _number(piece.y0), "z": _number(piece.z)},
            "cabinets": list(piece.cabinets),
            "cutouts": [{"kind": c.kind, "x0": _number(c.x0), "y0": _number(c.y0), "x1": _number(c.x1),
                         "y1": _number(c.y1), **({"shape": c.shape} if c.curved else {})}   # November 2026
                        for c in piece.cutouts]}
        if piece.framed:     # K+: a board with its own frame (a wall at another angle, a mitred corner)
            item["frame"] = {"angle": _number(piece.angle), "x": _number(piece.origin[0]),
                             "y": _number(piece.origin[1])}
            item["outline"] = [[_number(x), _number(y)] for x, y in piece.shape()]
            for cutout, entry in zip(piece.cutouts, item["cutouts"]):
                entry["local"] = [_number(v) for v in cutout.local]
        data["worktops"].append(item)
    solids = [s for s in solids if "parameters" in s]
    codes = piece_codes([s.get("name", "") for s in solids], fixed_numbers(solids))
    for model in solids:
        unit = production_id(code, codes.get(model.get("name", ""), ""), "")
        spec = SolidFurniture(**model["parameters"])
        from mobilya.domain.solid.model import plain_parameters    # D+ fields only when used
        data["solid_pieces"].append({
            "id": unit, "name": model.get("name", ""), "label": model.get("label", ""),
            "placement": {k: _number(model.get("placement", {}).get(k, 0.0)) for k in ("x", "y", "z", "rotation")},
            "parameters": _plain(plain_parameters(_solid_values(model["parameters"]))),
            "parts": _solid_parts(spec, unit, model.get("label", "")),
            "joints": [{"kind": kind, "description": text, "count": count}
                       for text, count, kind in joint_summary(spec.joints())],
            "hardware": [{"key": h.key, "name": h.name, "quantity": h.quantity, "unit": h.unit}
                         for h in solid_hardware(spec)]})
    if analysis is not None:
        data["hardware"] = [{"key": h.key, "name": h.name, "quantity": h.quantity, "unit": h.unit}
                            for h in analysis.hardware]
        cost = analysis.cost
        data["cost"] = {"currency": cost.currency, "materials_total": _number(cost.total),
                        "unpriced": len(cost.unpriced),
                        "lines": [{"category": line.category, "description": line.description,
                                   "quantity": _number(line.quantity), "unit": line.unit,
                                   "unit_price": _number(line.unit_price or 0.0), "total": _number(line.total),
                                   **({} if line.included else {"included": False})}
                                  for line in cost.lines]}
    room = (project.get("room") or {}).get("spec")
    if room:                                 # stage K: only projects with a room carry it
        data["room"] = room
    if project.get("face_boxes"):            # stage BP5: only projects with boxes of faces carry them
        from mobilya.services.bound import box_unit
        data["face_boxes"] = [{"id": box_unit(box, index), "label": box.get("label", ""),
                               "size": {"width": _number(box["size"][0]), "height": _number(box["size"][1]),
                                        "depth": _number(box["size"][2])},
                               "placement": {k: _number(box["placement"].get(k, 0.0))
                                             for k in ("x", "y", "z", "rotation")},
                               # a reference volume kept free; an outer box (every older file) writes nothing new
                               **({"mode": "inner"} if box.get("mode") == "inner" else {})}
                              for index, box in enumerate(project["face_boxes"], 1)]
    if project.get("bound"):                 # stage BP1: only projects with bound parts carry them
        from mobilya.services.bound import export_data as bound_data
        bound = bound_data(project, code)
        if bound:
            data["bound_parts"] = bound
    if labour is not None:
        data.setdefault("cost", {"currency": data["project"]["currency"], "materials_total": 0.0, "unpriced": 0,
                                 "lines": []})
        data["cost"]["labour"] = labour
    if quote is not None:
        data.setdefault("cost", {"currency": data["project"]["currency"], "materials_total": 0.0, "unpriced": 0,
                                 "lines": []})
        data["cost"]["quote"] = quote
    return data


def labour_data(lines: Iterable) -> list[dict[str, Any]]:
    return [{"operation": line.operation, "minutes": _number(line.minutes), "setup_minutes": _number(line.setup),
             "rate": _number(line.rate), "amount": _number(line.amount)} for line in lines]


def quote_data(quote: Any) -> dict[str, Any]:
    return {"material": _number(quote.material), "labour": _number(quote.labour),
            "overhead_rate": quote.overhead_rate, "margin_rate": quote.margin_rate, "vat_rate": quote.vat_rate,
            "net": _number(quote.net), "vat": _number(quote.vat), "total": _number(quote.total),
            "items": [{"name": i.name, "description": i.description, "price": _number(i.price)} for i in quote.items]}


def validation_errors(data: Any) -> list[str]:
    return json_schema.errors(data, load_schema())


def write_json(data: dict[str, Any], target: Path) -> str:
    """Check against the schema, then create the file (never overwrite)."""
    if not target.is_absolute() or target.suffix.lower() != ".json":
        raise FurnitureError(tr("An absolute .json output path is required."))
    problems = validation_errors(data)
    if problems:
        raise FurnitureError(tr("The project data does not match its schema: {problem}", problem=problems[0]))
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=1)
            stream.write("\n")
    except FileExistsError as exc:
        raise FurnitureError(tr("The file already exists; nothing was overwritten.")) from exc
    return str(target)


# ---------------------------------------------------------------------------------------------- import
@dataclass(frozen=True)
class ImportedItem:
    kind: str                    # "cabinet" | "solid"
    label: str
    parameters: dict[str, Any]
    placement: dict[str, float]
    order: int                   # unit number of the production ID (kept as ProductionNumber)


@dataclass(frozen=True)
class ImportedProject:
    label: str
    code: str
    items: list[ImportedItem]
    room: dict[str, Any] | None = None      # stage K: the kitchen room, rebuilt after the cabinets
    bound: tuple = ()                       # stage BP1: (label, unit number, specification), built last, in order
    boxes: tuple = ()                       # stage BP5: (unit, label, (width, height, depth), placement)


def _spec_values(cls: type, parameters: dict[str, Any], what: str) -> dict[str, Any]:
    known = {f.name: f for f in fields(cls)}
    unknown = set(parameters) - set(known)
    if unknown:
        raise FurnitureError(tr("{what}: unknown parameters {names}.", what=what, names=", ".join(sorted(unknown))))
    defaults = cls()
    values = {}
    for name, value in parameters.items():
        if isinstance(getattr(defaults, name), tuple) and isinstance(value, list):
            value = tuple(value)
        values[name] = value
    try:
        return asdict(cls(**values))
    except (TypeError, ValueError) as exc:
        raise FurnitureError(f"{what}: {exc}") from exc


def _unit_number(unit_id: str) -> int:
    """``M1-D3`` → 3 (the number the rebuilt cabinet keeps as its ProductionNumber)."""
    match = re.search(r"-[A-Z]+(\d+)$", unit_id or "")
    return int(match.group(1)) if match else 0


def read_project(source: Any) -> ImportedProject:
    """Parse and check an export (dict, JSON text or path); raises FurnitureError with a short reason."""
    from mobilya.domain.solid.model import SolidFurniture
    if isinstance(source, Path):
        try:
            source = source.read_text(encoding="utf-8")
        except OSError as exc:
            raise FurnitureError(tr("The file could not be read.")) from exc
    if isinstance(source, str):
        try:
            source = json.loads(source)
        except json.JSONDecodeError as exc:
            raise FurnitureError(tr("This is not a JSON file.")) from exc
    if not isinstance(source, dict) or source.get("format") != FORMAT:
        raise FurnitureError(tr("This is not a Freeniture project file."))
    major = str(source.get("schema_version", "")).split(".")[0]
    if major != SCHEMA_VERSION.split(".")[0]:
        raise FurnitureError(tr("Project file version {version} is not supported.",
                                version=source.get("schema_version")))
    problems = validation_errors(source)
    if problems:
        raise FurnitureError(tr("The project file does not match its schema: {problem}", problem=problems[0]))
    items = []
    older = str(source.get("schema_version", "")).split(".")[1:] == ["0"]
    for index, cabinet in enumerate(source.get("cabinets", [])):
        label = cabinet.get("label", "")
        parameters = cabinet["parameters"]
        if older:
            parameters = {**{name: LEGACY_DEFAULTS[name] for name in ADDED_IN_1_1}, **parameters}
        items.append(ImportedItem("cabinet", label, _spec_values(Cabinet, parameters, label or "Cabinet"),
                                  dict(cabinet["placement"]), _unit_number(cabinet.get("id", "")) or 10_000 + index))
    for index, piece in enumerate(source.get("solid_pieces", [])):
        label = piece.get("label", "")
        items.append(ImportedItem("solid", label, _spec_values(SolidFurniture, piece["parameters"], label or "Piece"),
                                  dict(piece["placement"]), _unit_number(piece.get("id", "")) or 10_000 + index))
    if not items and not source.get("bound_parts") and not source.get("face_boxes"):
        raise FurnitureError(tr("The project file has no cabinet or piece."))
    items.sort(key=lambda item: (item.kind != "cabinet", item.order))
    project = source["project"]
    room = source.get("room")
    if room is not None:
        from mobilya.domain.room import Room
        try:
            room = Room.from_json(room).to_json()
        except ValueError as exc:
            raise FurnitureError(tr("The project file does not match its schema: {problem}", problem=str(exc))) from exc
    bound = ()
    if source.get("bound_parts"):
        from mobilya.services.bound import imported
        bound = tuple(imported(source["bound_parts"]))
    boxes = tuple((box["id"], box.get("label", ""), (box["size"]["width"], box["size"]["height"],
                                                     box["size"]["depth"]), dict(box["placement"]),
                   box.get("mode", "outer"))
                  for box in source.get("face_boxes", []))
    return ImportedProject(project.get("label", ""), clean_project_code(project.get("code")), items, room, bound,
                           boxes)


def comparable(data: dict[str, Any]) -> dict[str, Any]:
    """An export without what differs between two documents of the same project (for round trips)."""
    data = json.loads(json.dumps(data))
    data.pop("created", None)
    for group in ("cabinets", "solid_pieces", "bound_parts"):
        for item in data.get(group, []):
            item.pop("name", None)
    return data
