"""The furniture canvas (Freeniture Tuvali, phase 1): design without a template.

``canvas_create`` draws the boundary (a rectangle seen from the front, with a depth); ``canvas_split`` divides a space
by a vertical or horizontal line, ``canvas_merge`` takes a line away, ``canvas_move`` puts it at another distance or
share, ``canvas_divider`` makes it a reference line or a panel shared by the spaces on both sides, ``canvas_outer`` puts
panels on the boundary's sides, ``canvas_function`` leaves a space open or puts shelves in it, ``canvas_resize`` gives
the boundary another size. Each change is checked against the project first (a space too small, a part that cannot be
made: refused with the reason) and is one Undo step; the dry run gives the design as it would be. The boards are bound
parts: the cut list, the joints, the holes and the CNC files are theirs.
"""
from typing import Any

from mobilya.domain.canvas import design as model
from mobilya.i18n import tr
from mobilya.services import canvas as service
from mobilya.errors import FurnitureError
from ..registry import EXPORT, MODEL, READ, ApiError, command
from ..schemas import label_schema, placement_schema

def _name() -> dict[str, Any]:
    return {"type": "string", "minLength": 1, "description": tr("The canvas (FreeCAD name, e.g. Canvas).")}


def _id(kind: str) -> dict[str, Any]:
    return {"type": "string", "pattern": "^S[0-9]+$" if kind == "space" else "^D[0-9]+$",
            "description": tr("A space (S1, S2 …).") if kind == "space" else tr("A divider (D1, D2 …).")}


def _thickness() -> dict[str, Any]:
    return {"type": "number", "minimum": model.THICKNESS_RANGE[0], "maximum": model.THICKNESS_RANGE[1],
            "description": tr("Panel thickness (mm).")}


def _place() -> dict[str, Any]:
    return {"rule": {"type": "string", "enum": list(model.RULES), "default": "ratio", "description": tr(
                "from_low: a distance from the left or bottom of the space; from_high: from the right or top; ratio: "
                "the share of the left or bottom space.")},
            "value": {"type": "number", "exclusiveMinimum": 0, "description": tr(
                "The distance (mm) or the share (0.01–0.99).")}}


def _canvas(session: Any, name: str) -> dict[str, Any]:
    found = next((m for m in (session.project() or {}).get("canvases", []) or [] if m.get("name") == name), None)
    if found is None:
        raise ApiError(tr("Canvas not found: {name}", name=name), "not_found")
    if found.get("problem"):
        raise ApiError(found["problem"], "invalid_arguments")
    return found


def _changed(session: Any, args: dict[str, Any], operation) -> tuple[dict[str, Any], model.Design, float | None]:
    """(the canvas, its new design, the shift of its origin), checked against the project (ValueError with the
    reason). An operation gives a design, or (design, shift): its origin moves along its x by the shift (the furniture
    pulled out on the left)."""
    found = _canvas(session, args["name"])
    old = model.Design.from_json(found["design"])
    design, shift = operation(old), None
    if isinstance(design, tuple):
        design, shift = design[0], (design[1] or None)
    placement = service.placed(found.get("placement"), old, design, shift)
    if placement != service.placed(found.get("placement"), old, old) and found.get("attached_to"):
        raise ValueError(tr("An attached canvas keeps its place: grow it to the right or up."))
    service.check(session.project() or {}, found["name"], found.get("label", ""), placement,
                  found.get("parameters", ""), design)
    return found, design, shift


def _run(session: Any, args: dict[str, Any], dry_run: bool, operation) -> dict[str, Any]:
    found, design, shift = _changed(session, args, operation)
    if dry_run:
        return service.describe({**found, "design": design.text(), "values": model.native_values(design)})
    result = session.require_cad().change_canvas(session.document, found["name"], design.text(),
                                                 **({"shift": shift} if shift is not None else {}))
    session.changed()
    return {"document": session.document, "name": found["name"], "changed": result.get("changed", True),
            "canvas": service.describe(_canvas(session, found["name"]), session.project())}


def _check(operation):
    def check(session: Any, args: dict[str, Any]) -> None:
        if session.light:
            return
        _changed(session, args, lambda design: operation(design, args))
    return check


# ---------------------------------------------------------------------------------------------- the boundary
def _initial(args: dict[str, Any]) -> model.Design:
    size = args["size"]
    outer = {side: float(args.get("panel_thickness", 18.0)) for side in args.get("panels", ())}
    top = _points(args.get("top"))
    height = max((z for _, z in top), default=size["height"])
    return model.Design(size["width"], height, size["depth"], outer=tuple(outer.items()), top=top)


def _points(value: Any) -> tuple:
    """The top contour as given: [[x, height], …] or [{"x", "z"}, …]."""
    if not value:
        return ()
    try:
        return tuple((float(p["x"]), float(p["z"])) if isinstance(p, dict) else (float(p[0]), float(p[1]))
                     for p in value)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError(tr("The top contour is a list of points (x, height) from the left to the right.")) from exc


def _attach_args(session: Any, args: dict[str, Any], design: model.Design) -> tuple[dict | None, dict | None]:
    """(placement, attach) of a canvas attached to the end of another (a second work plane), or (None, None)."""
    attach = args.get("attach")
    if not attach:
        return None, None
    host = _canvas(session, attach["to"])
    side = attach.get("side", "right")
    return service.attached_placement(host, side, design.width), {"to": host["name"], "side": side}


def _check_create(session: Any, args: dict[str, Any]) -> None:
    design = _initial(args)
    if args.get("attach") and not session.light:
        _attach_args(session, args, design)


@command("canvas_create", "Draw a canvas boundary",
         "Starts a design without a template: a boundary — a rectangle seen from the front, with a depth — that is its "
         "first space S1. Panels on its sides (left, right, bottom, top, back) are made at once when asked for. One "
         "Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("size",), check=_check_create,
         properties=lambda: {
             "size": {"type": "object", "required": ["width", "height", "depth"], "additionalProperties": False,
                      "properties": {key: {"type": "number", "minimum": model.SIZE_RANGE[0],
                                           "maximum": model.SIZE_RANGE[1]} for key in ("width", "height", "depth")}},
             "panels": {"type": "array", "items": {"type": "string", "enum": list(model.OUTER_SIDES)},
                        "description": tr("The sides of the boundary that get a panel.")},
             "panel_thickness": _thickness(), "label": label_schema(), "placement": placement_schema(),
             "top": _top_schema(),
             "attach": {"type": "object", "required": ["to"], "additionalProperties": False, "description": tr(
                 "A second work plane: the canvas stands at the right or left end of another, turned a quarter "
                 "towards the front, its back end at that one's back (an L); it follows that canvas's place and size."),
                 "properties": {"to": _name(), "side": {"type": "string", "enum": list(service.ATTACH_SIDES),
                                                         "default": "right"}}}},
         examples=({"size": {"width": 1800, "height": 600, "depth": 450},
                    "panels": ["left", "right", "bottom", "top"], "label": "TV ünitesi"},
                   {"size": {"width": 2400, "height": 2200, "depth": 600}, "panels": ["left", "right", "bottom"],
                    "top": [[0, 1000], [1200, 2200], [2400, 2200]], "label": "Çatı katı dolabı"}))
def canvas_create(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    design = _initial(args)
    placement, attach = _attach_args(session, args, design)
    placement = placement or args.get("placement")
    if dry_run:
        return service.describe(service.model("Canvas", args.get("label", ""), placement or {}, "", design))
    result = session.require_cad().create_canvas(session.document, design.text(), args.get("label"), placement,
                                                 **({"attach": attach} if attach else {}))
    session.changed()
    return {"document": session.document, "name": result["name"],
            "canvas": service.describe(_canvas(session, result["name"]), session.project())}


def _duplicate_args(session: Any, args: dict[str, Any]) -> tuple[dict[str, Any], model.Design, str, dict]:
    found = _canvas(session, args["name"])
    design = model.Design.from_json(found["design"])
    label = (args.get("label") or "").strip() or tr("{canvas} (copy)", canvas=found.get("label") or found["name"])
    return found, design, label, args.get("placement") or service.beside(found.get("placement"), design.width)


def _check_duplicate(session: Any, args: dict[str, Any]) -> None:
    if not session.light:
        _duplicate_args(session, args)


@command("canvas_duplicate", "Duplicate a canvas",
         "A copy of a canvas beside it (or at the placement given): the same design — spaces, lines, panels, fronts, "
         "joins — and its boards with the same settings (material, edge bands, grain, joints); new part IDs. One Undo "
         "step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name",), check=_check_duplicate,
         properties=lambda: {"name": _name(), "label": label_schema(), "placement": placement_schema()},
         examples=({"name": "Canvas"},))
def canvas_duplicate(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    found, design, label, placement = _duplicate_args(session, args)
    if dry_run:
        return service.describe(service.model("Canvas", label, placement, "", design))
    result = session.require_cad().create_canvas(session.document, design.text(), label, placement,
                                                 like=found["name"])
    session.changed()
    return {"document": session.document, "name": result["name"],
            "canvas": service.describe(_canvas(session, result["name"]), session.project())}


def _import(session: Any, args: dict[str, Any]):
    cad = session.cad if not session.light or session.cad is not None else None
    boxes_of = (lambda names: cad.board_boxes(session.document, names)) if cad is not None else (lambda names: [])
    return service.import_source(session.project() or {}, list(args["sources"]), boxes_of, args.get("choices"),
                                 args.get("place", "beside"))


def _check_import(session: Any, args: dict[str, Any]) -> None:
    if not session.light:
        _import(session, args)


@command("canvas_import", "Edit a model in a canvas",
         "Brings a model onto a canvas as an editable copy: a Freeniture cabinet by its own parts and parameters (equal "
         "bays stay equal, its shelves spread evenly), the boards of another model (bound parts, FreeCAD solids) by "
         "the boards running right across each space. The dry run is the preview: what became what, what is not "
         "carried over and why (the source keeps it), and the questions the boards leave open (choices). The source "
         "is not changed; hide_source hides it and, while it stays hidden, leaves it out of the lists and outputs "
         "(the copy takes its place, the same furniture is not made twice). One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("sources",), check=_check_import,
         properties=lambda: {
             "sources": {"type": "array", "minItems": 1, "items": {"type": "string", "minLength": 1},
                         "description": tr("The cabinet, or the objects whose solids are the boards (FreeCAD names).")},
             "choices": {"type": "object", "additionalProperties": {"type": "string"},
                         "description": tr("Answers to the preview's questions, by their keys.")},
             "place": {"type": "string", "enum": ["beside", "same"], "default": "beside",
                       "description": tr("The copy beside the source, or on it.")},
             "hide_source": {"type": "boolean", "default": False}, "label": label_schema()},
         examples=({"sources": ["Cabinet"]},))
def canvas_import(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    try:
        result, placement, label = _import(session, args)
    except ValueError as exc:
        raise ApiError(str(exc), "invalid_arguments") from exc
    preview = {**result.to_json(), "placement": placement, "label": args.get("label") or label,
               "size": [result.design.width, result.design.height, result.design.depth]}
    if dry_run:
        return preview
    made = session.require_cad().create_canvas(session.document, result.design.text(), preview["label"], placement)
    if args.get("hide_source"):
        session.require_cad().set_visible(session.document, list(args["sources"]), False, made["name"])
    session.changed()
    return {**preview, "document": session.document, "name": made["name"],
            "canvas": service.describe(_canvas(session, made["name"]), session.project())}


# ---------------------------------------------------------------------------------------------- changes
def _split(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.split(design, args["space"], args["axis"], args.get("rule", "ratio"), args.get("value", 0.5),
                       args.get("kind", "reference"), args.get("thickness", 18.0))


@command("canvas_split", "Split a space",
         "Divides a space of a canvas by a vertical (x) or a horizontal (z) line into two new spaces (left / right or "
         "bottom / top, with new identities); the line is a reference or one panel shared by both. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "space", "axis"), check=_check(_split),
         properties=lambda: {"name": _name(), "space": _id("space"),
                             "axis": {"type": "string", "enum": list(model.AXES), "description": tr(
                                 "x: a vertical line (left / right); z: a horizontal line (bottom / top).")},
                             **_place(), "kind": {"type": "string", "enum": list(model.KINDS), "default": "reference"},
                             "thickness": _thickness()},
         examples=({"name": "Canvas", "space": "S1", "axis": "x", "rule": "from_low", "value": 600,
                    "kind": "shared"},))
def canvas_split(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _split(design, args))


def _merge(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.merge(design, args["divider"])


@command("canvas_merge", "Merge two spaces",
         "Takes a divider away: its two spaces become the space they were split from (their identities retired; parts "
         "of theirs go, a panel on the line too). One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "divider"), check=_check(_merge),
         properties=lambda: {"name": _name(), "divider": _id("divider")},
         examples=({"name": "Canvas", "divider": "D1"},))
def canvas_merge(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _merge(design, args))


def _move(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.move(design, args["divider"], args["value"], args.get("rule"), args.get("ref"))


@command("canvas_move", "Move a divider",
         "Puts a divider at another distance from the left/bottom (or right/top) of its space, or at another share; "
         "the panel on it, the spaces beside it and their shelves follow. With rule align and ref it stands in line "
         "with another line (plus value, an offset in mm) and follows it from then on; another rule makes it "
         "independent again. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "divider", "value"), check=_check(_move),
         properties=lambda: {"name": _name(), "divider": _id("divider"), **_place(),
                             "rule": {"type": "string", "enum": [*model.RULES, model.ALIGN]},
                             "value": {"type": "number", "minimum": -model.SIZE_RANGE[1],
                                       "maximum": model.SIZE_RANGE[1]},
                             "ref": {**_id("divider"), "description": tr("align: the line it stands in line with.")}},
         examples=({"name": "Canvas", "divider": "D1", "value": 700},))
def canvas_move(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _move(design, args))


def _push(design: model.Design, args: dict[str, Any]) -> tuple[model.Design, float]:
    shift = float(args["by"]) if args["item"] == "left" else 0.0
    return model.push(design, args["item"], args["by"], args.get("rule")), shift


@command("canvas_push", "Push or pull a line or a side",
         "Push / pull: a line (D3) or a side of the furniture (left, right, top) moved by mm (+ to the "
         "right / up; the left side pulled out is a negative value). Every other line stays where it is in the room: "
         "only the spaces on both sides of what moved change size; equal spaces stay equal and a line in line with "
         "another moves with it. A line of equal spaces or at a share becomes the clear width before it (or rule). "
         "Pulled on the left the furniture grows to the left (its origin moves). One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "item", "by"), check=_check(_push),
         properties=lambda: {"name": _name(),
                             "item": {"type": "string", "pattern": "^(D[0-9]+|left|right|top)$", "description": tr(
                                 "A divider (D1, D2 …) or a side of the furniture: left, right, top.")},
                             "by": {"type": "number", "minimum": -model.SIZE_RANGE[1], "maximum": model.SIZE_RANGE[1],
                                    "description": tr("How far it moves (mm): + to the right or up.")},
                             "rule": {"type": "string", "enum": list(model.DISTANCE_RULES) + ["ratio"],
                                      "description": tr("The relation a line of equal spaces gets (width_low).")}},
         examples=({"name": "Canvas", "item": "right", "by": 300}, {"name": "Canvas", "item": "D1", "by": -50}))
def canvas_push(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _push(design, args))


def _space_size(design: model.Design, args: dict[str, Any]) -> tuple[model.Design, float]:
    if args.get("width") is None and args.get("height") is None:
        raise ValueError(tr("Give the space a clear width, a clear height or both."))
    return model.size_space(design, args["space"], args.get("width"), args.get("height"),
                            args.get("width_side", "auto"), args.get("height_side", "auto"))


@command("canvas_space_size", "Give a space its clear size",
         "A space's clear width and / or height (inside its boards), typed exactly. One side of it moves, as pushed by "
         "the mouse: auto moves the line on its right (top), else the line on its left (bottom) so the furniture keeps "
         "its size, else the furniture's own side; high / low / both choose it (both: each side half). The space beside "
         "the moved side gives or takes the difference; every other line stays where it is. Refused with the reason "
         "where a space would get too small. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "space"), check=_check(_space_size),
         properties=lambda: {"name": _name(), "space": _id("space"),
                             "width": {"type": "number", "minimum": 1, "maximum": model.SIZE_RANGE[1],
                                       "description": tr("The clear width (mm).")},
                             "height": {"type": "number", "minimum": 1, "maximum": model.SIZE_RANGE[1],
                                        "description": tr("The clear height (mm).")},
                             **{key: {"type": "string", "enum": list(model.SIZE_SIDES), "default": "auto",
                                      "description": tr("Which side moves: auto, high (right / top), low (left / "
                                                        "bottom) or both.")}
                                for key in ("width_side", "height_side")}},
         examples=({"name": "Canvas", "space": "S2", "width": 500},
                   {"name": "Canvas", "space": "S3", "width": 400, "width_side": "both"}))
def canvas_space_size(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _space_size(design, args))


def _divider(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.set_divider(design, args["divider"], args["kind"], args.get("thickness"))


@command("canvas_divider", "Make a divider a panel or a line",
         "A divider is a reference line (no board) or one panel shared by the spaces on both sides (made once). One "
         "Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "divider", "kind"), check=_check(_divider),
         properties=lambda: {"name": _name(), "divider": _id("divider"),
                             "kind": {"type": "string", "enum": list(model.KINDS)}, "thickness": _thickness()},
         examples=({"name": "Canvas", "divider": "D1", "kind": "shared", "thickness": 18},))
def canvas_divider(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _divider(design, args))


def _outer(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.set_outer(design, args["side"], args.get("thickness", 18.0) if args.get("panel", True) else None)


@command("canvas_outer", "A panel on the boundary",
         "Puts a panel on a side of the canvas's boundary (left, right, bottom, top, back) or takes it off; the spaces "
         "inside become narrower by it. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "side"), check=_check(_outer),
         properties=lambda: {"name": _name(), "side": {"type": "string", "enum": list(model.OUTER_SIDES)},
                             "panel": {"type": "boolean", "default": True}, "thickness": _thickness()},
         examples=({"name": "Canvas", "side": "back", "thickness": 8},))
def canvas_outer(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _outer(design, args))


def _split_equal(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.split_equal(design, args["space"], args["axis"], int(args["count"]), args.get("kind", "reference"),
                             args.get("thickness", 18.0))


@command("canvas_split_equal", "Share a space out equally",
         "Divides a space into a number of spaces of equal clear width (vertical lines) or height (horizontal lines), "
         "the panels taken off; they stay equal when the space changes. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "space", "axis", "count"),
         check=_check(_split_equal),
         properties=lambda: {"name": _name(), "space": _id("space"),
                             "axis": {"type": "string", "enum": list(model.AXES)},
                             "count": {"type": "integer", "minimum": 2, "maximum": model.MAX_EQUAL},
                             "kind": {"type": "string", "enum": list(model.KINDS), "default": "reference"},
                             "thickness": _thickness()},
         examples=({"name": "Canvas", "space": "S2", "axis": "x", "count": 3, "kind": "shared"},))
def canvas_split_equal(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _split_equal(design, args))


def _edge(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.set_edge(design, args["space"], args["side"],
                          args.get("thickness", 18.0) if args.get("panel", True) else None)


@command("canvas_edge", "A panel on a side of a space",
         "Puts a panel of its own on a side of a space (left, right, bottom, top, back) or takes it off: on the outer "
         "boundary, or on a reference line (each space on its own panel); never on a shared panel's line. One Undo "
         "step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "space", "side"), check=_check(_edge),
         properties=lambda: {"name": _name(), "space": _id("space"),
                             "side": {"type": "string", "enum": list(model.EDGE_SIDES)},
                             "panel": {"type": "boolean", "default": True}, "thickness": _thickness()},
         examples=({"name": "Canvas", "space": "S3", "side": "top", "thickness": 18},))
def canvas_edge(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _edge(design, args))


def _space(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.set_space(design, args["space"], args.get("depth"), args.get("min_width"), args.get("min_height"))


@command("canvas_space", "Depth and clearance of a space",
         "A space's own depth from the front (0: as deep as the space it was split from) and the clear width and "
         "height it keeps at least: a change that would leave it smaller is refused. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "space"), check=_check(_space),
         properties=lambda: {"name": _name(), "space": _id("space"),
                             **{key: {"type": "number", "minimum": 0, "maximum": model.SIZE_RANGE[1],
                                      "description": text} for key, text in (
                                 ("depth", tr("Its depth from the front (mm); 0: its parent's.")),
                                 ("min_width", tr("The clear width it keeps at least (mm); 0: none.")),
                                 ("min_height", tr("The clear height it keeps at least (mm); 0: none.")))}},
         examples=({"name": "Canvas", "space": "S3", "depth": 300, "min_width": 400},))
def canvas_space(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _space(design, args))


def _function(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.set_function(design, args["space"], args["function"], int(args.get("shelves", 0)),
                              int(args.get("fronts", 0)), args.get("hinge", "auto"))


@command("canvas_function", "Give a space a function",
         "Leaves a space open, puts shelves in it (spread evenly, in its clear space), doors (one or two; a flap "
         "hinged at its top or bottom; shelves behind them) or a stack of drawers. Doors hang on the board on their "
         "hinge side, drawers run on the boards beside them: the hinges, runners and handles are drilled by the "
         "cabinets' rules. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "space", "function"),
         check=_check(_function),
         properties=lambda: {"name": _name(), "space": _id("space"),
                             "function": {"type": "string", "enum": list(model.FUNCTIONS)},
                             "shelves": {"type": "integer", "minimum": 0, "maximum": model.MAX_SHELVES,
                                         "description": tr("Shelves (also behind doors).")},
                             "fronts": {"type": "integer", "minimum": 1, "maximum": model.MAX_DRAWERS,
                                        "description": tr("Doors: 1 or 2 side by side; drawers: how many.")},
                             "hinge": {"type": "string", "enum": list(model.HINGES), "default": "auto",
                                       "description": tr("One door: hinged on the left or right, or a flap at its "
                                                         "top or bottom; auto: the side with a board.")}},
         examples=({"name": "Canvas", "space": "S1", "function": "shelves", "shelves": 2},
                   {"name": "Canvas", "space": "S2", "function": "doors", "fronts": 2, "shelves": 1},
                   {"name": "Canvas", "space": "S3", "function": "drawers", "fronts": 3}))
def canvas_function(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _function(design, args))


def _cover(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.cover(design, args["spaces"], int(args.get("fronts", 1)), args.get("hinge", "auto"))


@command("canvas_cover", "Give several spaces a common door",
         "One door (or two side by side) over several spaces side by side or one above the other whose rectangles "
         "make one rectangle — over a shelf line, an upright, an arm and the body. A split space stands for the spaces "
         "in it. The spaces keep their shelves, their own doors or drawers give way, the boards between them stay "
         "behind the door. It hangs on the one board along its hinge side. Not under a slope. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "spaces"), check=_check(_cover),
         properties=lambda: {"name": _name(),
                             "spaces": {"type": "array", "items": _id("space"), "minItems": 1,
                                        "description": tr("The spaces behind the door (S2, S4 …).")},
                             "fronts": {"type": "integer", "minimum": 1, "maximum": 2, "default": 1,
                                        "description": tr("One door, or two side by side.")},
                             "hinge": {"type": "string", "enum": list(model.HINGES), "default": "auto",
                                       "description": tr("One door: hinged on the left or right, or a flap at its "
                                                         "top or bottom; auto: the side with a board.")}},
         examples=({"name": "Canvas", "spaces": ["S2", "S3"], "fronts": 2},))
def canvas_cover(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _cover(design, args))


def _uncover(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.uncover(design, args["space"])


@command("canvas_uncover", "Take a common door off",
         "The common door a space is behind taken off; the spaces stay open or with their shelves. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "space"), check=_check(_uncover),
         properties=lambda: {"name": _name(), "space": _id("space")},
         examples=({"name": "Canvas", "space": "S2"},))
def canvas_uncover(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _uncover(design, args))


def _fronts(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.set_fronts(design, **{key: args[key] for key in model.Fronts.__dataclass_fields__ if key in args})


@command("canvas_fronts", "Front settings of a canvas",
         "How every door and drawer front of the canvas is made: over the boards round its space (overlay: half over "
         "a panel shared with the space beside it) or inside it (inset), the gap round the fronts, their thickness, "
         "the handle (bar, knob, push to open, none) and the drawer box walls. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name",), check=_check(_fronts),
         properties=lambda: {"name": _name(),
                             "fit": {"type": "string", "enum": list(model.FITS)},
                             "gap": {"type": "number", "minimum": 0, "maximum": 10},
                             "thickness": {"type": "number", "minimum": 8, "maximum": 40},
                             "handle": {"type": "string", "enum": list(model.HANDLES)},
                             "handle_spacing": {"type": "integer", "enum": list(model.HANDLE_SPACINGS)},
                             "box_thickness": {"type": "number", "minimum": 10, "maximum": 25}},
         examples=({"name": "Canvas", "fit": "inset", "gap": 2, "handle": "knob"},))
def canvas_fronts(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _fronts(design, args))


def _top_schema() -> dict[str, Any]:
    return {"type": "array", "minItems": 2, "description": tr(
                "The top contour: points [x, height] from the left side (x 0) to the right side (x the width), "
                "straight between them — a slope under a roof, a knee wall and a slope, a ridge."),
            "items": {"type": "array", "minItems": 2, "items": {"type": "number"}}}


def _top(design: model.Design, args: dict[str, Any]) -> model.Design:
    if args.get("top_panel_off"):           # asked for: the top panel off in the same step
        design = model.set_outer(design, "top", None)
    if args.get("space"):                   # a section's own top: an arm's slope, a side at an angle
        return model.set_section_top(design, args["space"], _points(args.get("top")))
    return model.set_top(design, _points(args.get("top")))


@command("canvas_top", "The top contour of a canvas",
         "Gives the boundary — or one section on the outside of the furniture (space) — a top of straight pieces: a "
         "slope under a roof, a knee wall and a slope, a ridge, a steep piece that is a side at an angle — or flat "
         "again (an empty list). The boundary takes the highest point's height; the sides, the uprights and the backs "
         "under it are cut to it (trapezoids, bevels), the shelves stay under its lowest point, and the outer top "
         "panel follows it, one board along each piece. A back under two pieces and fronts under a slope are "
         "refused. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "top"), check=_check(_top),
         properties=lambda: {"name": _name(), "top": {**_top_schema(), "minItems": 0},
                             "space": {**_id("space"), "description": tr(
                                 "A section's own top (points over it, from its left side to its right one); "
                                 "without it the boundary's.")},
                             "top_panel_off": {"type": "boolean", "default": False, "description": tr(
                                 "Take the outer top panel off in the same step (a board does not lie along a "
                                 "slope).")}},
         examples=({"name": "Canvas", "top": [[0, 1400], [2400, 2200]]},))
def canvas_top(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _top(design, args))


def _resize(design: model.Design, args: dict[str, Any]) -> model.Design:
    size = args.get("size") or {}
    return model.resize(design, size.get("width"), size.get("height"), size.get("depth"))


@command("canvas_resize", "Resize a canvas",
         "Another width, height or depth for the boundary: dividers at a distance keep it, shares keep their share, "
         "the parts follow. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "size"), check=_check(_resize),
         properties=lambda: {"name": _name(), "size": {
             "type": "object", "additionalProperties": False,
             "properties": {key: {"type": "number", "minimum": model.SIZE_RANGE[0], "maximum": model.SIZE_RANGE[1]}
                            for key in ("width", "height", "depth")}}},
         examples=({"name": "Canvas", "size": {"width": 2000}},))
def canvas_resize(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _resize(design, args))


def _grow(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.grow(design, args["space"], args["side"], args["size"])


@command("canvas_grow", "Grow an arm out of a space",
         "A new section of the furniture beside a space on its outside (to the left, the right or up), as high (wide) "
         "as the space and size mm out: L, T, C, U and stepped shapes are this done again. Its panels stand in line "
         "with the boards round the space (it follows them when they move); the rest of the bounding box stays empty. "
         "On the left the canvas's origin moves so the body keeps its place. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "space", "side", "size"),
         check=_check(_grow),
         properties=lambda: {"name": _name(), "space": _id("space"),
                             "side": {"type": "string", "enum": list(model.GROW_SIDES)},
                             "size": {"type": "number", "minimum": model.MIN_SPACE, "maximum": model.SIZE_RANGE[1],
                                      "description": tr("How far the arm reaches out (mm).")}},
         examples=({"name": "Canvas", "space": "S3", "side": "right", "size": 600},))
def canvas_grow(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _grow(design, args))


def _remove(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.remove(design, args["space"])


@command("canvas_remove", "Remove a space from the furniture",
         "Takes a space out of the furniture — an arm, a part of one, a hole or a notch in the body: an empty place; "
         "the outline's boards go round it, empty places side by side fold into one and an empty strip at the edge "
         "goes. S1 itself stays; the rest must still be one piece. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "space"), check=_check(_remove),
         properties=lambda: {"name": _name(), "space": _id("space")},
         examples=({"name": "Canvas", "space": "S7"},))
def canvas_remove(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _remove(design, args))


def _board() -> dict[str, Any]:
    return {"type": "string", "minLength": 2, "description": tr(
        "A board by its key: a shared panel (D4, a shelf or an upright), a space's bottom or top (S7:bottom), the "
        "furniture's (outer:bottom).")}


def _align(design: model.Design, args: dict[str, Any]) -> model.Design:
    if args.get("join"):
        return model.join(design, args["to"], args["board"])
    return model.align(design, args["board"], args["to"])


@command("canvas_align", "Align two boards (and join them)",
         "Puts a board in line with another (their middles in one plane): the line it stands on follows the other's "
         "from then on. With join the two become one board running through the shared panel between them — a shelf "
         "through an upright (cut there into a piece below and one above), an upright through a shelf (cut into a "
         "piece on its left and one on its right). No space changes size. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "board", "to"), check=_check(_align),
         properties=lambda: {"name": _name(), "board": _board(), "to": _board(),
                             "join": {"type": "boolean", "default": False, "description": tr(
                                 "Join them into one board through the panel between them.")}},
         examples=({"name": "Canvas", "board": "S7:bottom", "to": "D4", "join": True},))
def canvas_align(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _align(design, args))


def _separate(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.separate(design, args["board"])


@command("canvas_separate", "Separate joined boards",
         "A board joined with others is a board of its own again; they stay in line, the upright is whole again. One "
         "Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "board"), check=_check(_separate),
         properties=lambda: {"name": _name(), "board": _board()},
         examples=({"name": "Canvas", "board": "S7:bottom"},))
def canvas_separate(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _separate(design, args))


def _plinth(design: model.Design, args: dict[str, Any]) -> model.Design:
    return model.set_plinth(design, args["plinth"])


@command("canvas_plinth", "The plinth of a canvas",
         "Raises the outer bottom panel off the floor by the plinth (0: on the floor): the sides keep reaching the "
         "floor, every space starts above the plinth and its shelves, doors and drawers follow their rules. Refused "
         "without a bottom panel or when a space would get too low. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "plinth"), check=_check(_plinth),
         properties=lambda: {"name": _name(), "plinth": {
             "type": "number", "minimum": model.PLINTH_RANGE[0], "maximum": model.PLINTH_RANGE[1],
             "description": tr("The gap under the bottom panel (mm).")}},
         examples=({"name": "Canvas", "plinth": 100},))
def canvas_plinth(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _run(session, args, dry_run, lambda design: _plinth(design, args))


# ---------------------------------------------------------------------------------------------- templates (phase 4)
def _store():
    from mobilya.services import canvas_templates
    return canvas_templates


@command("canvas_template_list", "List the canvas templates",
         "The canvas templates: those that come with Freeniture and the workshop's own — each a design of spaces, "
         "relations and functions to start from (not a closed furniture type).",
         access=READ, examples=({},))
def canvas_template_list(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    try:
        return {"templates": [t.summary() for t in _store().templates(session.settings.data_dir)]}
    except FurnitureError as exc:
        raise ApiError(str(exc), "invalid_arguments") from exc


def _check_template_save(session: Any, args: dict[str, Any]) -> None:
    _store().check_name(args["template"])


@command("canvas_template_save", "Keep a canvas as a template",
         "Keeps a canvas's design — its spaces, relations, functions, panels, depths, top contour and front "
         "settings — under a name, to start other canvases from it at any size. A template with the same name is "
         "replaced only with replace.",
         access=EXPORT, needs_document=True, required=("name", "template"), check=_check_template_save,
         properties=lambda: {"name": _name(),
                             "template": {"type": "string", "minLength": 1, "maxLength": 60,
                                          "description": tr("Name of the template.")},
                             "replace": {"type": "boolean", "default": False}},
         examples=({"name": "Canvas", "template": "Atölye TV ünitesi"},))
def canvas_template_save(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    found = _canvas(session, args["name"])
    design = model.Design.from_json(found["design"])
    if dry_run:
        return {"template": _store().key_of(args["template"]), "name": args["template"]}
    try:
        key, result = _store().save(session.settings.data_dir, args["template"], design, bool(args.get("replace")))
    except FurnitureError as exc:
        raise ApiError(str(exc), "exists") from exc
    return {"template": key, "name": args["template"], "result": result}


def _from_template(session: Any, args: dict[str, Any]) -> model.Design:
    try:
        return _store().made(_store().template(session.settings.data_dir, args["template"]), args.get("size"))
    except FurnitureError as exc:
        raise ApiError(str(exc), "not_found") from exc


def _check_template_create(session: Any, args: dict[str, Any]) -> None:
    _from_template(session, args)


@command("canvas_template_create", "Start a canvas from a template",
         "A new canvas from a template, at its own size or another one: the relations keep their meaning (equal spaces "
         "stay equal, kept widths and minimum clearances are kept); a size they cannot take is refused with the "
         "reason. Every part of it can be changed afterwards. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("template",), check=_check_template_create,
         properties=lambda: {
             "template": {"type": "string", "minLength": 1, "description": tr("The template's key.")},
             "size": {"type": "object", "additionalProperties": False,
                      "properties": {key: {"type": "number", "minimum": model.SIZE_RANGE[0],
                                           "maximum": model.SIZE_RANGE[1]} for key in ("width", "height", "depth")}},
             "label": label_schema(), "placement": placement_schema()},
         examples=({"template": "wardrobe", "size": {"width": 2400}, "label": "Gardırop"},))
def canvas_template_create(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    design = _from_template(session, args)
    if dry_run:
        return service.describe(service.model("Canvas", args.get("label", ""), args.get("placement") or {}, "",
                                              design))
    result = session.require_cad().create_canvas(session.document, design.text(), args.get("label"),
                                                 args.get("placement"))
    session.changed()
    return {"document": session.document, "name": result["name"],
            "canvas": service.describe(_canvas(session, result["name"]), session.project())}


@command("canvas_template_delete", "Delete a canvas template",
         "Takes one of the workshop's own canvas templates away (those that come with Freeniture stay).",
         access=EXPORT, required=("template",),
         properties=lambda: {"template": {"type": "string", "minLength": 1}},
         examples=({"template": "atolye_tv_unitesi"},))
def canvas_template_delete(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if dry_run:
        return {"template": args["template"]}
    try:
        _store().delete(session.settings.data_dir, args["template"])
    except FurnitureError as exc:
        raise ApiError(str(exc), "not_found") from exc
    return {"template": args["template"]}


# ---------------------------------------------------------------------------------------------- reading, deleting
@command("canvas_describe", "Describe a canvas",
         "Every space (its clear size, its function), every divider (where it stands, a line or a shared panel), the "
         "boards made (bound parts) and the history of splits and merges.",
         access=READ, needs_document=True, properties=lambda: {"name": _name()}, examples=({"name": "Canvas"},))
def canvas_describe(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    project = session.project() or {}
    if args.get("name"):
        return service.describe(_canvas(session, args["name"]), project)
    return {"canvases": [service.describe(m, project) for m in project.get("canvases", []) or []
                         if not m.get("problem")]}


@command("canvas_delete", "Delete a canvas",
         "The canvas with its boards (one Undo step); bound parts of your own on its faces keep their place as orphans.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name",),
         properties=lambda: {"name": _name()}, examples=({"name": "Canvas"},))
def canvas_delete(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    found = _canvas(session, args["name"])
    if dry_run:
        return {"name": found["name"]}
    session.require_cad().delete_canvas(session.document, found["name"])
    session.changed()
    return {"document": session.document, "name": found["name"]}
