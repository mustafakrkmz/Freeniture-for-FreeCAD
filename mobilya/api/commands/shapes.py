"""A board's own shape (November 2026): drawn in FreeCAD's Sketcher and taken back.

The shape itself is the part's ``shape`` exception (``mobilya.domain.board_shape``), so ``part_change`` sets the ready
shapes (rounded, chamfered or notched corners, arched or hollow edges) and an outline written out. These two commands
are the Sketcher's way: ``part_shape_sketch`` puts a sketch of the board's outline on its face and opens it,
``part_shape_take`` reads what was drawn back as the board's shape (one Undo step) and removes the sketch.
"""
from typing import Any

from mobilya.domain.board_shape import parse_shape
from mobilya.i18n import tr
from ..registry import MODEL, ApiError, command
from ..schemas import name_schema
from .parts import _role_schema

SHAPE_TEXT = ("The shape of a board, one feature per ';' in the board's own terms (u along its length from edge S1, v "
              "along its width from edge L1): round corner=S1L1 radius=50; chamfer corner=S2L2 length=30 width=30; "
              "notch corner=S1L2 length=100 width=70; arch edge=L2 rise=50 (bowed out, its ends lower); hollow "
              "edge=L1 rise=30 (bowed in); or an outline of its own: outline 0,0 600,0 600,700,0.4142 0,700 (corners "
              "u,v, a third number the bulge of an arc to the next corner). The rectangle stays the blank (cut list, "
              "saw); a shape that would cut away a hole is refused.")


def _board(session: Any, args: dict[str, Any]) -> None:
    if session.light:
        return
    model = session.cabinet(args["name"])
    roles = {part.get("role") for part in model.get("parts", ())}
    if args["role"] not in roles:
        raise ApiError(tr("{part} is not in the cabinet now.", part=args["role"]), "not_found")


@command("part_shape_sketch", "Draw a board's shape in the Sketcher",
         "Puts a sketch of a board's outline (as it is now) on its face, with the rectangle it is cut from as "
         "construction lines, and opens it in FreeCAD's Sketcher: lines, arcs, curves, all FreeCAD can draw. "
         "part_shape_take then makes what was drawn the board's shape. The sketch stays outside the cabinet; no Undo "
         "step of the model.",
         access=MODEL, undo_steps=0, needs_document=True, required=("name", "role"), check=_board,
         properties=lambda: {"name": name_schema(), "role": _role_schema(),
                             "edit": {"type": "boolean", "default": True,
                                      "description": tr("Open the sketch in the Sketcher.")}},
         examples=({"name": "Cabinet", "role": "left"},))
def part_shape_sketch(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if dry_run:
        return {"name": args["name"], "role": args["role"]}
    result = session.require_cad().open_shape_sketch(session.document, args["name"], args["role"],
                                                     bool(args.get("edit", True)))
    return {"document": session.document, **result}


@command("part_shape_take", "Take the drawn shape",
         "Reads the board's sketch (its largest closed outline: lines, arcs; other curves in steps of 0.05 mm) back as "
         "the board's shape, checked like every part exception (inside the board, not crossing itself, no hole cut "
         "away), and removes the sketch. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "role"), check=_board,
         properties=lambda: {"name": name_schema(), "role": _role_schema()},
         examples=({"name": "Cabinet", "role": "left"},))
def part_shape_take(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if dry_run:
        return {"name": args["name"], "role": args["role"]}
    result = session.require_cad().take_shape_sketch(session.document, args["name"], args["role"])
    session.changed()
    features = parse_shape(result["shape"])
    return {"document": session.document, "name": result["name"], "role": args["role"], "shape": result["shape"],
            "corners": len(features[0].points) if features and features[0].kind == "outline" else 0}


__all__ = ["SHAPE_TEXT", "part_shape_sketch", "part_shape_take"]
