"""Every output of the panel as a command: lists, PDFs, CNC files, project data, STEP and TechDraw pages.

The data is worked out exactly as the panel does it (same services, same writers, the user's prices,
machine profile and label design), so a file from a command equals the file from the button. A target
that exists is refused unless ``overwrite`` is given; then the old file is kept as ``.bak`` (see
``mobilya.api.files``). A dry run checks everything and reports the target without writing.
The PDF writers paint with Qt: they run inside FreeCAD (also FreeCADCmd) or with PySide6.
"""
from pathlib import Path
from typing import Any, Callable

from mobilya.domain.cabinet import Cabinet
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from .. import files, preview
from ..registry import EXPORT, MODEL, READ, ApiError, command
from ..schemas import describe, name_schema, overwrite_schema, path_schema

_QT: list = []        # the QApplication made for a headless run (kept alive)


def ensure_qt() -> None:
    """A Qt application for painting PDFs; made offscreen when there is none (FreeCADCmd, scripts)."""
    import os
    try:
        from mobilya.ui.qt import QApplication
    except ImportError as exc:
        raise ApiError(tr("PDF exports need Qt: run them in FreeCAD or install PySide6."), "no_qt") from exc
    if QApplication.instance() is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _QT.append(QApplication([]))


# ---------------------------------------------------------------------------------------------- data
def _bound(session: Any) -> list[dict[str, Any]]:
    """Stage BP1: the bound parts of the project (their boards join the cut list, sheets, cost, labels, CNC)."""
    from mobilya.services.bound import parts
    return parts(session.project())


def _analysis(session: Any) -> Any:
    from mobilya.services.project import analyze
    models = session.cabinets()
    bound = _bound(session)
    if not models and not bound:
        return None
    return analyze(models, session.catalog, (session.project() or {}).get("worktops"), session.code(), bound)


def _solid_sheets(session: Any, names: list[str] | None = None) -> list:
    from mobilya.domain.solid.model import SolidFurniture
    from mobilya.ui.solid_pdf import SolidSheet
    ids = preview.piece_ids(session)
    sheets = []
    for model in session.solids():
        if names and model["name"] not in names:
            continue
        spec = SolidFurniture(**model["parameters"])
        sheets.append(SolidSheet(model.get("label", model["name"]), spec, session.catalog.species_for(spec.species),
                                 ids.get(model["name"], ""), session.catalog.woods(spec)))
    return sheets


def _solid_rows(session: Any, names: list[str] | None = None) -> list:
    from mobilya.domain.solid.model import SolidFurniture
    from mobilya.domain.solid.stock import stock_rows
    ids = preview.piece_ids(session)
    rows = []
    for model in session.solids():
        if names and model["name"] not in names:
            continue
        rows += stock_rows(SolidFurniture(**model["parameters"]), model.get("label", model["name"]),
                           ids.get(model["name"], ""))
    return rows


def _selected(session: Any, names: list[str] | None) -> list[dict[str, Any]]:
    models = session.cabinets()
    if names:
        missing = [n for n in names if n not in {m["name"] for m in models}]
        if missing:
            raise ApiError(tr("Cabinet not found: {name}", name=", ".join(missing)), "not_found")
        models = [m for m in models if m["name"] in names]
    return models


def _project_label(session: Any) -> str:
    return (session.project() or {}).get("label", "")


def _cut_rows(session: Any, args: dict[str, Any]) -> list:
    """The cut-list rows of the run_task export: the whole project, or the cabinets named."""
    from mobilya.services.cutlist import from_model, from_project, unit_ids
    project = session.project() or {}
    code = session.code()
    if not args.get("names"):
        rows = from_project(project.get("cabinets", []), project.get("worktops", ()), code)
        if _bound(session):
            from mobilya.services.bound import rows as bound_rows
            rows += bound_rows(_bound(session), code)
        return rows
    units = unit_ids(project.get("cabinets", []), code)
    rows = []
    for model in _selected(session, args["names"]):
        rows += from_model(model, units.get(model["name"], ""))
        if _bound(session):                              # the bound parts placed in this cabinet
            from mobilya.services.bound import rows as bound_rows
            rows += bound_rows(_bound(session), code, model["name"])
    return rows


def _drilled(session: Any, names: list[str] | None) -> list:
    """The drilled cabinets (with the holes of bound parts' joints in them) and, for the whole project, the drilled
    bound parts (stage BP3)."""
    from mobilya.domain.drilling import model_extra
    from mobilya.services.drilling_export import DrilledCabinet
    units = preview.project_units(session)
    entries = [DrilledCabinet.of(m.get("label", m["name"]), Cabinet.of(m["parameters"]),
                                 m.get("placement", {}).get("z", 0.0), units.get(m["name"], ""), model_extra(m))
               for m in _selected(session, names)]
    if not names and _bound(session):
        from mobilya.services.bound_joints import drilled
        entries += drilled(_bound(session), session.code())
    return entries


def _export(session: Any, args: dict[str, Any], dry_run: bool, suffixes: tuple[str, ...],
            prepare: Callable[[], Any], writer: Callable[[Path, Any], Any], summary: Callable[[Any], dict] = None,
            qt: bool = False) -> dict[str, Any]:
    target = files.resolve(session, args["path"], suffixes)
    data = prepare()                      # refuses an empty export already in a dry run
    info = summary(data) if summary else {}
    if dry_run:
        return {**files.plan(target, bool(args.get("overwrite"))), **info}
    if qt:
        ensure_qt()
    target.parent.mkdir(parents=True, exist_ok=True)
    written, backup = files.write(target, bool(args.get("overwrite")), lambda path: writer(path, data))
    return {"path": str(written), "backup": backup, **info}


def _names_schema() -> dict[str, Any]:
    return {"type": "array", "items": {"type": "string"}, "description": tr(
        "Only these cabinets (internal names); default: every cabinet of the project.")}


def _file_properties(suffix: str, **extra: Any) -> Callable[[], dict[str, Any]]:
    def build() -> dict[str, Any]:
        return {"path": path_schema(suffix), "overwrite": overwrite_schema(),
                **{key: value() for key, value in extra.items()}}
    return build


# ---------------------------------------------------------------------------------------------- lists
def _profile_schema() -> dict[str, Any]:
    from mobilya.services.cutlist import PROFILES
    return {"type": "string", "enum": list(PROFILES), "default": "generic", "description": tr(
        "CSV format: generic (semicolon, Excel/LibreOffice), optimizer (cut optimiser import), excel, or custom "
        "(only the columns given in 'columns', in that order).")}


def _columns_schema() -> dict[str, Any]:
    from mobilya.services.cutlist import COLUMN_KEYS, DEFAULT_COLUMNS
    return {"type": "array", "items": {"type": "string", "enum": list(COLUMN_KEYS)}, "description": tr(
        "For the custom profile: the columns, in their order (default: {columns}).",
        columns=", ".join(DEFAULT_COLUMNS))}


@command("export_cutlist_csv", "Export the cut list (CSV)",
         "The cut list of the project (or of some cabinets) with the production IDs, sizes, saw sizes, edge bands "
         "and grain, as the Cut list tab writes it.", access=EXPORT, needs_document=True, required=("path",),
         properties=_file_properties(".csv", names=_names_schema, profile=_profile_schema,
                                     columns=_columns_schema,
                                     grouped=lambda: {"type": "boolean", "default": False,
                                                      "description": tr("Group identical parts")}),
         examples=({"path": "cut_list.csv", "profile": "optimizer"},))
def export_cutlist_csv(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.cutlist import export_csv, group_rows

    def prepare() -> list:
        rows = _cut_rows(session, args)
        if not rows:
            raise ApiError(tr("There is no cabinet to export."), "empty")
        return group_rows(rows) if args.get("grouped") else rows
    return _export(session, args, dry_run, (".csv",), prepare,
                   lambda path, rows: export_csv(rows, path, args.get("profile", "generic"), catalog=session.catalog,
                                                 columns=args.get("columns")),
                   lambda rows: {"rows": len(rows), "parts": sum(r.quantity for r in rows)})


@command("export_banding_csv", "Export the edge-banding list (CSV)",
         "Every banded part with its banded edges and metres, as the Production tab writes it.", access=EXPORT,
         needs_document=True, required=("path",), properties=_file_properties(".csv", names=_names_schema))
def export_banding_csv(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.cutlist import band_rows, export_band_csv, group_rows

    def prepare() -> list:
        rows = group_rows(_cut_rows(session, args))
        if not band_rows(rows):
            raise ApiError(tr("No part has an edge band."), "empty")
        return rows
    return _export(session, args, dry_run, (".csv",), prepare, lambda path, rows: export_band_csv(rows, path),
                   lambda rows: {"rows": len(band_rows(rows))})


@command("export_hole_csv", "Export the hole list (CSV)",
         "Every hole and groove of the drilled parts in face coordinates, as the Holes tab writes it.",
         access=EXPORT, needs_document=True, required=("path",), properties=_file_properties(".csv", names=_names_schema))
def export_hole_csv(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.drilling_export import export_hole_csv as write

    def prepare() -> list:
        entries = _drilled(session, args.get("names"))
        if not entries:
            raise ApiError(tr("The project has no cabinet; choose 'Cabinet in the form'."), "empty")
        return entries
    return _export(session, args, dry_run, (".csv",), prepare, lambda path, entries: write(entries, path),
                   lambda entries: {"cabinets": len(entries)})


@command("export_stock_csv", "Export the solid-wood stock list (CSV)",
         "Net and rough sizes, volume and species of every solid-wood part, as the Solid wood tab writes it.",
         access=EXPORT, needs_document=True, required=("path",), properties=_file_properties(".csv"))
def export_stock_csv(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.solid_stock import export_stock_csv as write

    def prepare() -> list:
        rows = _solid_rows(session)
        if not rows:
            raise ApiError(tr("There is no solid-wood piece to draw."), "empty")
        return rows
    return _export(session, args, dry_run, (".csv",), prepare, lambda path, rows: write(rows, path),
                   lambda rows: {"rows": len(rows)})


def _board_properties() -> dict[str, Any]:
    """D+: the boards the workshop has and the plan's settings (every one optional)."""
    from mobilya.domain.solid import boards as board_model
    number = lambda text, default: {"type": "number", "minimum": 0, "default": default,  # noqa: E731
                                    "description": text, "x-unit": "mm"}
    board = {"type": "object", "additionalProperties": False, "required": ["species", "thickness", "length", "width"],
             "properties": {"species": {"type": "string", "minLength": 1, "maxLength": 120,
                                        "description": describe("Wood species")},
                            "thickness": number(describe("Sawn thickness", "mm"), 32), "length": number(describe("Length", "mm"), 3000),
                            "width": number(describe("Width", "mm"), 200),
                            "count": {"type": "integer", "minimum": 0, "default": 0,
                                      "description": tr("How many the workshop has; 0 = as many as needed.")}}}
    return {"boards": {"type": "array", "items": board, "default": [], "description": tr(
                "Rough boards the workshop has; the rest is planned on boards to buy.")},
            "board_length": number(describe("Longest board to buy", "mm"), board_model.DEFAULT_BOARD[0]),
            "board_width": number(describe("Usual width of a board to buy", "mm"),
                                  board_model.DEFAULT_BOARD[1]),
            "end_margin": number(describe("Checked ends cut off", "mm"), board_model.END_MARGIN),
            "edge_margin": number(describe("Waney edges ripped off", "mm"), board_model.EDGE_MARGIN),
            "kerf": number(describe("Saw kerf", "mm"), board_model.KERF),
            "names": {"type": "array", "items": {"type": "string"}, "description": tr(
                "Only these pieces (internal names); default: every piece of the project.")}}


def _board_plan(session: Any, args: dict[str, Any]):
    from mobilya.services.board_plan import plan_of
    rows = _solid_rows(session, args.get("names"))
    if not rows:
        raise ApiError(tr("There is no solid-wood piece to list."), "empty")
    try:
        return plan_of(rows, args)
    except ValueError as exc:
        raise ApiError(str(exc), "refused") from exc


@command("export_board_plan_pdf", "Export the cutting plan for the boards (PDF)",
         "Which part comes out of which rough board: the boards from above with the crosscuts, rip cuts and parts, "
         "the saw cuts in order, the boards to buy and the yield. Grain along every part; rough sizes as in the "
         "stock list.", access=EXPORT, needs_document=True, required=("path",),
         properties=lambda: {**_file_properties(".pdf")(), **_board_properties()},
         examples=({"path": "boards.pdf", "boards": [{"species": "Meşe", "thickness": 40, "length": 2500,
                                                      "width": 180, "count": 4}]},))
def export_board_plan_pdf(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    def write(path: Path, plan) -> str:
        from mobilya.ui.board_pdf import write_board_plan_pdf
        return write_board_plan_pdf(plan, path, _project_label(session))
    return _export(session, args, dry_run, (".pdf",), lambda: _board_plan(session, args), write,
                   lambda plan: {"boards": plan.board_count, "yield": round(plan.yield_share, 4)}, qt=True)


@command("solid_board_plan", "Plan the rough boards",
         "The cutting plan of the solid-wood parts as data: every board with its sections, strips and parts (mm from "
         "the board's end and edge), the saw cuts in order, the yield and the parts that need wider stock.",
         access=READ, needs_document=True, properties=_board_properties, examples=({},))
def solid_board_plan(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.board_plan import plan_data
    return plan_data(_board_plan(session, args))


@command("export_appliance_csv", "Export the appliance list (CSV)",
         "Every appliance of the kitchen with its unit, size and the niche, slot or cut-out it needs.",
         access=EXPORT, needs_document=True, required=("path",), properties=_file_properties(".csv"))
def export_appliance_csv(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.kitchen import appliance_rows, export_appliance_csv as write

    def prepare() -> list:
        return appliance_rows(session.cabinets(), session.catalog.appliances, session.code())
    return _export(session, args, dry_run, (".csv",), prepare, lambda path, rows: write(rows, path),
                   lambda rows: {"rows": len(rows)})


# ---------------------------------------------------------------------------------------------- PDFs
@command("export_report_pdf", "Export the production report (PDF)",
         "The production report of the whole project: cabinets, cut list, sheets, hardware, cost and the "
         "solid-wood pieces.", access=EXPORT, needs_document=True, required=("path",),
         properties=_file_properties(".pdf", fronts=lambda: {"type": "boolean", "default": True,
                                                              "description": tr("Draw doors and drawer fronts")}))
def export_report_pdf(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.domain.solid.stock import DEFAULT_WASTE

    def prepare() -> tuple:
        analysis = _analysis(session)
        sheets = _solid_sheets(session)
        solid = (sheets, session.catalog.currency, DEFAULT_WASTE) if sheets else None
        if not session.project() or not (analysis or solid):
            raise ApiError(tr("The report needs at least one cabinet in the project."), "empty")
        return analysis, {**session.project(), "appliance_types": session.catalog.appliances}, solid

    def write(path: Path, data: tuple) -> str:
        from mobilya.ui.report import write_pdf
        analysis, project, solid = data
        return write_pdf(analysis, project, path, bool(args.get("fronts", True)), solid)
    return _export(session, args, dry_run, (".pdf",), prepare, write, qt=True)


@command("export_drawing_pdf", "Export the cabinet drawings (PDF)",
         "One A4 sheet per cabinet at a true scale: front view, inside view, side section, a 3D view and the title "
         "block.", access=EXPORT, needs_document=True, required=("path",),
         properties=_file_properties(".pdf", names=_names_schema, inside_view=lambda: {
             "type": "boolean", "description": tr("PDF: also a 3D view without fronts")}))
def export_drawing_pdf(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    def prepare() -> list:
        from mobilya.domain.drilling import model_extra
        from mobilya.services.bound import rows as bound_rows
        from mobilya.ui.drawing_pdf import DrawingSheet
        units = preview.project_units(session)
        bound, code = _bound(session), session.code()
        chosen = _selected(session, args.get("names"))
        sheets = [DrawingSheet(m.get("label", m["name"]), Cabinet.of(m["parameters"]), m.get("placement", {}).get("z", 0.0),
                               units.get(m["name"], ""), model_extra(m), tuple(bound_rows(bound, code, m["name"])))
                  for m in chosen]
        # the whole project: the bound and canvas boards placed in no cabinet, a sheet each at the end
        loose = () if args.get("names") else tuple(bound_rows(bound, code, skip_hosts={m["name"] for m in chosen}))
        if not sheets and not loose:
            raise ApiError(tr("The project has no cabinet to draw; choose 'Cabinet in the form'."), "empty")
        return sheets, loose

    def write(path: Path, prepared: tuple) -> str:
        from mobilya.ui.drawing_pdf import write_drawing_pdf
        sheets, loose = prepared
        inside = args.get("inside_view", bool(session.prefs.get("drawing_inside_view", True)))
        parts = bool(session.prefs.get("drawing_part_sheets", True))     # the panel's choice
        return write_drawing_pdf(sheets, path, _project_label(session), bool(inside), parts, loose)
    ensure_qt()             # the drawing sheets are Qt-free data, but their module paints
    return _export(session, args, dry_run, (".pdf",), prepare, write,
                   lambda prepared: {"sheets": len(prepared[0]), "boards": len(prepared[1])}, qt=True)


@command("export_drilling_pdf", "Export the drilling plan (PDF)",
         "A numbered hole drawing and table for every panel face.", access=EXPORT, needs_document=True,
         required=("path",), properties=_file_properties(".pdf", names=_names_schema))
def export_drilling_pdf(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    def prepare() -> list:
        entries = _drilled(session, args.get("names"))
        if not entries:
            raise ApiError(tr("The project has no cabinet; choose 'Cabinet in the form'."), "empty")
        return entries

    def write(path: Path, entries: list) -> str:
        from mobilya.ui.drilling_pdf import write_drilling_pdf
        return write_drilling_pdf(entries, path, _project_label(session))
    ensure_qt()
    return _export(session, args, dry_run, (".pdf",), prepare, write, lambda entries: {"cabinets": len(entries)},
                   qt=True)


@command("export_exploded_pdf", "Export the exploded view (PDF)",
         "One A4 page per cabinet, as the panel's Exploded view tab saves it: the cabinet pulled apart with its stored "
         "settings (cabinet_explode), numbered parts, the parts list with sizes and the assembly order.",
         access=EXPORT, needs_document=True, required=("path",),
         properties=_file_properties(".pdf", names=_names_schema, holes=lambda: {
             "type": "boolean", "default": True, "description": tr(
                 "Draw the holes of the drilling plan on the parts")}))
def export_exploded_pdf(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    def prepare() -> list:
        from mobilya.ui.exploded_pdf import ExplodedSheet
        units = preview.project_units(session)
        sheets = [ExplodedSheet.of(m, units.get(m["name"], ""), holes=bool(args.get("holes", True)))
                  for m in _selected(session, args.get("names")) if "error" not in m]
        if not sheets:
            raise ApiError(tr("The project has no cabinet to draw; choose 'Cabinet in the form'."), "empty")
        return sheets

    def write(path: Path, sheets: list) -> str:
        from mobilya.ui.exploded_pdf import write_exploded_pdf
        return write_exploded_pdf(sheets, path, _project_label(session))
    ensure_qt()             # the sheets are data, but their module paints
    return _export(session, args, dry_run, (".pdf",), prepare, write, lambda sheets: {"sheets": len(sheets)}, qt=True)


@command("export_sheets_pdf", "Export the drawing sheets (PDF)",
         "Every drawing sheet of the project (drawing_sheets), a page each at its paper size and true scale: the views, "
         "sections and details where they stand, every cut board hatched by its material, and the title block.",
         access=EXPORT, needs_document=True, required=("path",),
         properties=_file_properties(".pdf", sheets=lambda: {
             "type": "array", "items": {"type": "string"},
             "description": tr("Only these sheets (their ids); default: every sheet with a view.")}))
def export_sheets_pdf(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    def prepare() -> tuple:
        from mobilya.domain.cabinet import Cabinet as Spec
        from mobilya.services.sheets import Sheets
        project = session.project()
        sheets = [s for s in Sheets.read(project.get("sheets", "")).sheets
                  if s.views and (not args.get("sheets") or s.id in args["sheets"])]
        if not sheets:
            raise ApiError(tr("No sheet has a view yet: place a front, side or top view on a sheet first."), "empty")
        models = {m["name"]: m for m in project.get("cabinets", []) if "error" not in m}
        return sheets, {name: Spec(**m["parameters"]) for name, m in models.items()}, models, project

    def write(path: Path, prepared: tuple) -> str:
        from mobilya.domain.hatch_patterns import own_patterns
        from mobilya.services.company import company_of
        from mobilya.ui.sheet_paint import write_sheets_pdf
        sheets, cabinets, models, project = prepared
        company = company_of(session.prefs)
        info = {"project": project.get("label", ""), "code": project.get("code", ""), "company": company.name,
                "logo": company.logo}
        return write_sheets_pdf(sheets, path, cabinets, list(getattr(session.catalog, "board_materials", []) or []),
                                models, info, own_patterns(session.settings.data_dir))
    ensure_qt()
    return _export(session, args, dry_run, (".pdf",), prepare, write, lambda prepared: {"sheets": len(prepared[0])},
                   qt=True)


@command("export_solid_drawing_pdf", "Export the solid-wood drawings (PDF)",
         "One sheet per solid-wood piece: views, joint detail, a 3D view and the title block.", access=EXPORT,
         needs_document=True, required=("path",), properties=_file_properties(".pdf", names=lambda: {
             "type": "array", "items": {"type": "string"},
             "description": tr("Only these pieces (internal names); default: every piece of the project.")}))
def export_solid_drawing_pdf(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    ensure_qt()

    def prepare() -> list:
        sheets = _solid_sheets(session, args.get("names"))
        if not sheets:
            raise ApiError(tr("There is no solid-wood piece to draw."), "empty")
        return sheets

    def write(path: Path, sheets: list) -> str:
        from mobilya.ui.solid_pdf import write_solid_drawing_pdf
        return write_solid_drawing_pdf(sheets, path, _project_label(session))
    return _export(session, args, dry_run, (".pdf",), prepare, write, lambda sheets: {"sheets": len(sheets)}, qt=True)


@command("export_room_pdf", "Export the room drawing (PDF)",
         "The kitchen plan and every wall elevation with the cabinets and appliances.", access=EXPORT,
         needs_document=True, required=("path",), properties=_file_properties(".pdf"))
def export_room_pdf(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.cutlist import unit_ids
    ensure_qt()

    def write(path: Path, data: Any) -> str:
        from mobilya.ui.room_pdf import write_room_pdf
        return write_room_pdf(session.room(), session.cabinets(), path, _project_label(session),
                              unit_ids(session.cabinets(), session.code()), session.catalog.appliances)
    return _export(session, args, dry_run, (".pdf",), lambda: None, write, qt=True)


@command("export_installation_pdf", "Export the installation drawing (PDF)",
         "For the fitter: the installation sheet (order of work, checks, heights, hanging rails, plugs, legs and "
         "worktop joints), the plan with the units numbered in installation order and every wall with running "
         "dimensions from the corner, heights from the floor and the service points. Needs a room.", access=EXPORT,
         needs_document=True, required=("path",), properties=_file_properties(".pdf"))
def export_installation_pdf(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.cutlist import unit_ids
    from mobilya.services.installation import install_plan
    ensure_qt()

    def prepare() -> Any:
        units = unit_ids(session.cabinets(), session.code())
        try:
            return install_plan(session.room(), session.cabinets(), units), units
        except FurnitureError as exc:            # no room, or no unit in it: one sentence, no file
            raise ApiError(str(exc), "empty") from exc

    def write(path: Path, data: Any) -> str:
        from mobilya.ui.installation_pdf import write_installation_pdf
        return write_installation_pdf(session.room(), session.cabinets(), path, _project_label(session), data[1],
                                      session.catalog.appliances)
    return _export(session, args, dry_run, (".pdf",), prepare, write,
                   lambda data: {"units": len(data[0].numbered), "warnings": data[0].warnings}, qt=True)


def _label_properties() -> dict[str, Any]:
    from mobilya.services.labels import LAYOUTS
    return {"scope": {"type": "string", "enum": ["project", "cabinet", "piece", "material"], "default": "project",
                      "description": tr("Which parts: the whole project, one cabinet, one solid-wood piece or one "
                                        "material.")},
            "name": {"type": "string", "description": tr("The cabinet or piece for scope cabinet/piece.")},
            "material": {"type": "string", "description": tr("The material for scope material.")},
            "layout": {"type": "string", "enum": [*LAYOUTS, "custom"], "description": tr(
                "Label size; default: the one chosen in the panel (custom: the panel's own sheet).")},
            "start": {"type": "integer", "minimum": 1, "default": 1, "description": tr(
                "On a sheet that was partly used, start at this label (counted row by row).")},
            "company": {"type": "string", "description": tr("Company name; default: the one in the panel.")}}


def _label_options(session: Any, args: dict[str, Any]) -> Any:
    from mobilya.services.labels import DEFAULT_LAYOUT, LAYOUTS, LabelDesign, LabelOptions, custom_layout
    prefs = session.prefs
    key = args.get("layout") or prefs.get("label_layout", DEFAULT_LAYOUT)
    if key == "custom":
        saved = prefs.get("label_custom", {})
        defaults = {"columns": 3, "rows": 7, "left": 7.25, "right": 7.17, "top": 15.15, "bottom": 15.15,
                    "gap_x": 2.54, "gap_y": 0.0}
        values = {k: saved.get(k, v) if isinstance(saved.get(k, v), (int, float)) else v for k, v in defaults.items()}
        layout = custom_layout(int(values["columns"]), int(values["rows"]), values["left"], values["top"],
                               values["right"], values["bottom"], values["gap_x"], values["gap_y"])
    else:
        layout = LAYOUTS.get(key, LAYOUTS[DEFAULT_LAYOUT])
    skip = 0 if layout.roll else min(int(args.get("start", 1)) - 1, layout.per_page - 1)
    company = args.get("company", prefs.get("label_company", ""))
    return LabelOptions(layout, str(company).strip(), prefs.get("label_logo", ""), skip,
                        LabelDesign.from_json(prefs.get("label_design", {})))


def _labels(session: Any, args: dict[str, Any]) -> list:
    from mobilya.services.cutlist import from_model
    from mobilya.services.labels import cabinet_labels, solid_labels
    project = _project_label(session) or tr("Furniture project")
    scope = args.get("scope", "project")
    if scope == "piece":
        session.solid(args.get("name", ""))
        return solid_labels(_solid_rows(session, [args["name"]]), project)
    if scope == "cabinet":
        model = session.cabinet(args.get("name", ""))
        return cabinet_labels(from_model(model, preview.project_units(session).get(model["name"], "")), project,
                              session.catalog.edge_bands)
    analysis = _analysis(session)
    labels = cabinet_labels(list(analysis.rows) if analysis else [], project, session.catalog.edge_bands) + \
        solid_labels(_solid_rows(session),
                                                                                            project)
    if scope == "material":
        labels = [label for label in labels if label.material == args.get("material")]
    return labels


@command("export_labels_pdf", "Export the part labels (PDF)",
         "One label per part with its production ID, size, edge-band diagram, grain, holes, Code 128 and QR code, "
         "in the label design chosen in the panel.", access=EXPORT, needs_document=True, required=("path",),
         properties=lambda: {"path": path_schema(".pdf"), "overwrite": overwrite_schema(), **_label_properties()})
def export_labels_pdf(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    ensure_qt()

    def prepare() -> tuple:
        labels = _labels(session, args)
        if not labels:
            raise ApiError(tr("There are no parts to label."), "empty")
        return labels, _label_options(session, args)

    def write(path: Path, data: tuple) -> str:
        from mobilya.ui.labels_pdf import write_labels_pdf
        labels, options = data
        return write_labels_pdf(labels, path, options, _project_label(session) or tr("Furniture project"))
    return _export(session, args, dry_run, (".pdf",), prepare, write,
                   lambda data: {"labels": len(data[0]), "pages": data[1].pages(len(data[0]))}, qt=True)


def _quote(session: Any) -> tuple:
    """(quote, labour lines) of the project, as the Cost tab works them out."""
    from mobilya.domain.solid.stock import DEFAULT_WASTE
    from mobilya.services.labour import LabourSettings, build_quote, labour_lines, project_work, quote_items
    analysis = _analysis(session)
    solids = _solid_sheets(session)
    settings = LabourSettings.from_json(session.catalog.labour)
    work = project_work(analysis, solids)
    lines = labour_lines(work, settings)
    items, material, unpriced = quote_items(analysis, session.catalog, solids, DEFAULT_WASTE)
    quote = build_quote(items, work, settings, material, session.catalog.currency, unpriced) if items else None
    return quote, lines, settings


@command("export_quote_pdf", "Export the quote (PDF)",
         "A numbered quote (kept in the quote history) with material, labour, overhead, margin and VAT from the "
         "user's prices and rates.", access=EXPORT, needs_document=True, required=("path", "customer"),
         properties=lambda: {
             "path": path_schema(".pdf"), "overwrite": overwrite_schema(),
             "customer": {"type": "string", "minLength": 1, "description": tr("Customer name and address")},
             "notes": {"type": "string", "default": "", "description": tr("A note on the quote")},
             "breakdown": {"type": "boolean", "default": False, "description": tr("Add the cost breakdown")},
             "render": {"type": "boolean", "description": tr(
                 "Put the project's last render on the quote (default: the render settings' choice)")}})
def export_quote_pdf(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.quote_history import DEFAULT_PREFIX, FOLDER, QuoteHistory, clean_prefix
    ensure_qt()
    history = QuoteHistory(session.settings.data_dir / FOLDER)
    prefix = clean_prefix(session.prefs.get("quote_prefix", DEFAULT_PREFIX))

    def prepare() -> tuple:
        quote, lines, settings = _quote(session)
        if quote is None:
            raise ApiError(tr("The quote needs at least one cabinet or piece."), "empty")
        return quote, lines, settings

    def write(path: Path, data: tuple) -> str:
        import tempfile
        from mobilya.services.company import company_of, terms_of
        from mobilya.ui.quote_pdf import write_stored_quote
        from mobilya.ui.quote_picture import capture_project
        quote, lines, settings = data
        company, terms = company_of(session.prefs), terms_of(session.prefs)
        with tempfile.TemporaryDirectory(prefix="mobilya-quote-") as folder:
            document = str(getattr(session, "document", "") or "")
            from mobilya.services.render import last_render
            wanted = args.get("render", session.prefs.get("render_in_quote", True))
            picture = last_render(session.settings.output_dir, _project_label(session)) if wanted else None
            if picture is None:                 # no render of the project: the 3D view as it is
                picture = capture_project(document, Path(folder) / "picture.png")    # none without FreeCAD's window
            stored = history.add(quote, lines, prefix, args["customer"].strip(), _project_label(session),
                                 company.text(), int(settings.quote["validity"]), str(args.get("notes", "")).strip(),
                                 bool(args.get("breakdown")), company_info=company.to_json(), terms=terms.to_json(),
                                 picture=picture)
        write.number = stored.number
        return write_stored_quote(stored, path, history)

    def info(data: tuple) -> dict[str, Any]:
        quote = data[0]
        return {"net": round(quote.net, 2), "vat": round(quote.vat, 2), "total": round(quote.total, 2),
                "currency": quote.currency, "unpriced": quote.unpriced,
                "number": history.next_number(prefix)}
    result = _export(session, args, dry_run, (".pdf",), prepare, write, info, qt=True)
    if not dry_run:
        result["number"] = getattr(write, "number", result.get("number"))
    return result


# ---------------------------------------------------------------------------------------------- files for machines
def _machine_profile(session: Any, which: str) -> Any:
    from mobilya.services.machining import DEFAULT_PROFILE, MachineProfile
    data = session.prefs.get("machine_profile", {}) if which == "saved" else {}
    if not data:
        return DEFAULT_PROFILE
    try:
        return MachineProfile.from_json(data)
    except FurnitureError:
        return DEFAULT_PROFILE


def _cnc_properties() -> dict[str, Any]:
    from mobilya.services.drilling_export import FORMATS
    return {"folder": {"type": "string", "minLength": 1, "description": tr(
                "A NEW folder for the CNC files; a relative path is taken from the Freeniture output folder.")},
            "overwrite": overwrite_schema(),
            "formats": {"type": "array", "items": {"type": "string", "enum": list(FORMATS)}, "description": tr(
                "dxf, gcode, svg, sheet (one program per sheet), edge (edge programs), horizontal (horizontal drilling "
                "unit), flip (second sides, with sheet), mpr (woodWOP MPR for Homag, EXPERIMENTAL: try it on the machine "
                "before production); default: the panel's choice.")},
            "names": _names_schema(),
            "machine": {"type": "string", "enum": ["saved", "standard"], "default": "saved", "description": tr(
                "Machine profile: the one saved in the panel or the standard one.")}}


@command("export_cnc", "Export the CNC files",
         "A new folder with one DXF (and G-code, SVG, sheet, edge, horizontal and second-side programs, and the "
         "experimental woodWOP MPR files, when asked) per drilled face, the hole list and a README; with the whole "
         "project also the worktops and one page per sheet.",
         access=EXPORT, needs_document=True, required=("folder",), properties=_cnc_properties,
         examples=({"folder": "CNC_kitchen", "formats": ["dxf", "gcode"]},))
def export_cnc(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.domain.layout import worktop_joints, worktop_pieces
    from mobilya.services.drilling_export import VENDOR_FORMATS, export_cnc as write, hole_rows, worktop_stem
    from mobilya.services.machining import worktop_jobs
    folder = files.resolve(session, args["folder"])
    formats = tuple(args.get("formats") or session.prefs.get("cnc_formats", ["dxf"])) or ("dxf",)
    profile = _machine_profile(session, args.get("machine", "saved"))
    entries = _drilled(session, args.get("names"))
    project_scope = not args.get("names")
    code = session.code()
    worktops = []
    if project_scope:
        pieces = worktop_pieces(session.cabinets()) if session.cabinets() else []
        worktops = worktop_jobs(pieces, worktop_joints(pieces), code, lambda piece, side: worktop_stem(piece, side, code))
    analysis = _analysis(session) if project_scope else None
    rows = list(analysis.rows) if analysis else None
    boards = []
    if project_scope and _bound(session):      # stage BP1: the outline of every bound board
        from mobilya.services.bound import face_jobs
        boards = face_jobs(_bound(session), code)
    if not entries and not boards:
        raise ApiError(tr("The project has no cabinet; choose 'Cabinet in the form'."), "empty")
    if not hole_rows(entries) and not worktops and not boards:
        raise ApiError(tr("There are no holes; nothing to export."), "empty")
    if dry_run:
        return {**files.plan(folder, bool(args.get("overwrite"))), "formats": list(formats),
                "cabinets": len(entries), "profile": profile.name}
    if "sheet" in formats:
        ensure_qt()

    def run(path: Path) -> Any:
        result = write(entries, path, profile, formats, worktops, session.catalog, rows, code, boards)
        if result.sheets:
            from mobilya.ui.sheet_pdf import write_sheet_pdf
            write_sheet_pdf(list(result.sheets), profile, path / "sheets.pdf", _project_label(session))
        return result
    result, backup = files.write(folder, bool(args.get("overwrite")), run)
    answer = {"folder": result.folder, "files": result.files, "warnings": list(result.warnings),
              "summary": result.summary(), "backup": backup}
    if set(formats) & set(VENDOR_FORMATS):     # stage M: say it with the answer too
        answer["experimental"] = tr("Experimental — do not use for production before it has been tried on the machine")
    return answer


@command("export_json", "Export the project data (JSON)",
         "The whole project in one open, documented file (project.schema.json): parameters, parts with IDs, sizes, "
         "edges, holes and grooves, worktops, hardware, cost, labour and quote.", access=EXPORT, needs_document=True,
         required=("path",), properties=_file_properties(".json"))
def export_json(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.project_json import export_data, labour_data, quote_data, validation_errors, write_json

    def prepare() -> dict[str, Any]:
        project = session.project() or {}
        if not project.get("cabinets") and not project.get("solids") and not _bound(session):
            raise ApiError(tr("Create or open a project with at least one cabinet or piece first."), "empty")
        quote, lines, _ = _quote(session)
        return export_data({**project, "code": session.code()}, _analysis(session), session.catalog,
                           project.get("solids", []), labour_data(lines), quote_data(quote) if quote else None)

    def info(data: dict[str, Any]) -> dict[str, Any]:
        problems = validation_errors(data)
        return {"cabinets": len(data["cabinets"]), "solid_pieces": len(data["solid_pieces"]),
                "bound_parts": len(data.get("bound_parts", [])), "valid": not problems, "problems": problems[:5]}
    return _export(session, args, dry_run, (".json",), prepare, lambda path, data: write_json(data, path), info)


@command("export_step", "Export STEP",
         "The 3D model of the project as STEP (what is shown: drilled panels, fittings, worktops, solid-wood parts).",
         access=EXPORT, needs_document=True, required=("path",), properties=_file_properties(".step"))
def export_step(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    def prepare() -> None:
        if not session.cabinets() and not session.solids() and not _bound(session):
            raise ApiError(tr("There is no cabinet to export."), "empty")
    return _export(session, args, dry_run, (".step", ".stp"), prepare,
                   lambda path, _: session.cad.export_step(session.document, path))


@command("export_techdraw", "Make a TechDraw page",
         "A native FreeCAD drawing page (views at a standard scale, dimensions, title block) of a cabinet, a "
         "solid-wood piece or the whole project, in the project file. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("drawing",),
         properties=lambda: {"drawing": {"type": "string", "enum": ["cabinet", "solid", "project"], "description": tr(
             "What the page shows: a cabinet, a solid-wood piece or the whole project.")},
             "name": {"type": "string", "description": tr("The cabinet or piece (internal name).")}})
def export_techdraw(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    kind = args["drawing"]
    if kind == "cabinet":
        model = session.cabinet(args.get("name", ""))
        target, code = model["name"], preview.project_units(session).get(model["name"], "")
    elif kind == "solid":
        model = session.solid(args.get("name", ""))
        target, code = model["name"], preview.piece_ids(session).get(model["name"], "")
    else:
        target, code = None, session.code()
        if not session.cabinets() and not session.solids() and not _bound(session):
            raise ApiError(tr("There is no cabinet to export."), "empty")
    if dry_run:
        return {"drawing": kind, "target": target, "code": code}
    page = session.cad.create_techdraw(session.document, kind, target, _project_label(session), code,
                                       session.prefs.get("label_company", ""))
    return {"document": session.document, "page": page.get("page"), "label": page.get("label")}
