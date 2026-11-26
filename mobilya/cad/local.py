"""Direct access to the FreeCAD model from the workbench (same process, GUI thread).

Every operation is a single document transaction in ``cabinets``/``project``; this adapter
turns their exceptions into short user messages and logs the full traceback.
"""
from functools import wraps
import logging
from pathlib import Path
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from . import cabinets, project

LOG = logging.getLogger("mobilya")


def _guard(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except FurnitureError:
            raise
        except (ValueError, RuntimeError) as exc:
            LOG.exception("Operation %s failed", function.__name__)
            raise FurnitureError(tr(str(exc))) from exc
        except Exception as exc:
            LOG.exception("Unexpected failure in %s", function.__name__)
            raise FurnitureError(tr("The FreeCAD operation failed. Details are in the Freeniture log file.")) from exc
    return wrapper


class LocalCad:
    @_guard
    def inspect_environment(self) -> dict[str, Any]:
        import FreeCAD
        return {"freecad_version": list(FreeCAD.Version()[:3]), "documents": list(FreeCAD.listDocuments())}

    @_guard
    def new_project(self, label: str = "") -> str:
        return project.new_project(label)

    @_guard
    def create_cabinet(self, document: str, cabinet: Cabinet, label: str | None = None,
                       placement: dict[str, float] | None = None) -> dict[str, str]:
        from dataclasses import asdict
        return cabinets.create_cabinet(document, asdict(cabinet), label, placement)

    @_guard
    def resize_cabinet(self, document: str, name: str, cabinet: Cabinet, label: str | None = None,
                       placement: dict[str, float] | None = None) -> dict[str, str]:
        from dataclasses import asdict
        return cabinets.resize_cabinet(document, name, asdict(cabinet), label, placement)

    @_guard
    def delete_cabinet(self, document: str, name: str) -> str:
        return cabinets.delete_cabinet(document, name)

    @_guard
    def change_parts(self, document: str, name: str, changes: list, title: str = "Change part") -> dict[str, Any]:
        """Stage O1: part exceptions set or reset, one Undo step (see cabinets.change_parts)."""
        return cabinets.change_parts(document, name, changes, title)

    @_guard
    def open_shape_sketch(self, document: str, name: str, role: str, edit: bool = True) -> dict[str, Any]:
        """November 2026: a board's shape drawn in the Sketcher (no Undo step of the model)."""
        return cabinets.open_shape_sketch(document, name, role, edit)

    @_guard
    def take_shape_sketch(self, document: str, name: str, role: str) -> dict[str, Any]:
        """November 2026: the board's sketch as its shape (one Undo step), the sketch removed."""
        return cabinets.take_shape_sketch(document, name, role)

    @_guard
    def rebuild_cabinet(self, document: str, name: str) -> dict[str, Any]:
        """Stage O2: a cabinet built again by its settings; native edits of its parts go back (one Undo step)."""
        return cabinets.rebuild_cabinet(document, name)

    @_guard
    def paint_edge_bands(self, document: str | None, bands: list, materials: list | None = None) -> int:
        """The library's band colours on the banded edges and its material colours on the boards in 3D (view only)."""
        return cabinets.paint_edge_bands(document, bands, materials)

    @_guard
    def show_marks(self, document: str, on: bool = True) -> int:
        """Stage O2: outline the parts made differently from the rule in 3D (view only)."""
        return cabinets.show_marks(document, on)

    @_guard
    def inspect_cabinet(self, document: str, name: str) -> dict[str, Any]:
        return cabinets.inspect_cabinet(document, name)

    @_guard
    def inspect_project(self, document: str) -> dict[str, Any]:
        return cabinets.inspect_project(document)

    @_guard
    def list_cabinets(self) -> list[dict[str, str]]:
        return cabinets.list_cabinets()

    @_guard
    def set_fronts_visible(self, document: str, visible: bool) -> int:
        return cabinets.set_fronts_visible(document, visible)

    @_guard
    def set_xray(self, document: str, on: bool, smart: bool = False) -> bool:
        """November 2026: X-Ray (or Smart X-Ray) of the document's 3D view, as the toolbar buttons do; view only."""
        import FreeCAD
        if not getattr(FreeCAD, "GuiUp", False):
            raise ValueError(tr("X-Ray needs FreeCAD's 3D view."))
        doc = cabinets.document(document)
        if FreeCAD.ActiveDocument is not doc:
            FreeCAD.setActiveDocument(doc.Name)
        from mobilya.ui import xray
        return xray.set_smart(on) if smart else xray.set_xray(on)

    @_guard
    def undo(self, document: str) -> str:
        return cabinets.undo(document)

    @_guard
    def redo(self, document: str) -> str:
        return cabinets.redo(document)

    @_guard
    def history(self, document: str) -> dict[str, Any]:
        return cabinets.history(document)

    @_guard
    def activate_document(self, document: str) -> None:
        project.activate_document(document)

    @_guard
    def open_document(self, path: Path) -> str:
        return project.open_document(str(path.resolve()))

    @_guard
    def save_document(self, document: str, path: Path) -> str:
        return project.save_document(document, str(path.resolve()))

    @_guard
    def save_in_place(self, document: str) -> str:
        return project.save_in_place(document)

    @_guard
    def document_info(self, document: str) -> dict[str, str]:
        return project.document_info(document)

    @_guard
    def export_step(self, document: str, path: Path) -> str:
        return project.export_step(document, str(path.resolve()))

    @_guard
    def render_parts(self, document: str) -> dict[str, Any]:
        from . import render
        return render.render_parts(document)

    @_guard
    def set_assembly_notes(self, document: str, text: str) -> str:
        """The user's notes in the assembly guide, in the document's metadata (no transaction)."""
        from . import project
        return project.set_assembly_notes(document, text)

    @_guard
    def set_drawing_sheets(self, document: str, text: str) -> str:
        """The project's drawing sheets in the document's metadata (no transaction)."""
        from . import project
        return project.set_drawing_sheets(document, text)

    @_guard
    def set_project_code(self, document: str, code: str) -> str:
        return project.set_project_code(document, code)

    @_guard
    def set_production_rules(self, document: str, text: str) -> str:
        return project.set_production_rules(document, text)

    @_guard
    def set_project_defaults(self, document: str, text: str) -> str:
        return project.set_project_defaults(document, text)

    @_guard
    def set_production_number(self, document: str, name: str, number: int) -> int:
        return project.set_production_number(document, name, number)

    @_guard
    def upgrade_numbers(self, document: str) -> bool:
        return project.upgrade_numbers(document)

    @_guard
    def create_techdraw(self, document: str, kind: str, name: str | None, project_label: str, code: str,
                        author: str = "") -> dict[str, Any]:
        """Stage E5: a native TechDraw page; opened in the GUI when there is one."""
        from . import techdraw
        result = techdraw.create_page(document, kind, name, project_label, code, author)
        try:
            import FreeCAD
            page = FreeCAD.getDocument(document).getObject(result["page"])
            if page is not None and getattr(page, "ViewObject", None) is not None:
                page.ViewObject.doubleClicked()
        except Exception:  # noqa: BLE001 - showing the page is a convenience
            LOG.info("The TechDraw page could not be opened automatically", exc_info=True)
        return result

    # Stage D: solid-wood pieces (tables, coffee tables, benches, chairs).
    @_guard
    def create_solid(self, document: str, spec: dict[str, Any], label: str | None = None,
                     placement: dict[str, float] | None = None) -> dict[str, str]:
        from .solid import pieces
        return pieces.create_piece(document, spec, label, placement)

    @_guard
    def update_solid(self, document: str, name: str, spec: dict[str, Any], label: str | None = None,
                     placement: dict[str, float] | None = None) -> dict[str, str]:
        from .solid import pieces
        return pieces.update_piece(document, name, spec, label, placement)

    @_guard
    def change_solid_parts(self, document: str, name: str, changes: list, title: str = "Change part"
                           ) -> dict[str, Any]:
        """Stage D+: exceptions of a solid-wood piece's parts set or reset, one Undo step."""
        from .solid import pieces
        return pieces.change_parts(document, name, changes, title)

    @_guard
    def delete_solid(self, document: str, name: str) -> str:
        from .solid import pieces
        return pieces.delete_piece(document, name)

    @_guard
    def inspect_solids(self, document: str) -> list[dict[str, Any]]:
        from .solid import pieces
        return pieces.inspect_pieces(document)

    # Stage K: the kitchen room and changes to several units at once.
    @_guard
    def create_room(self, document: str, spec: dict[str, Any]) -> dict[str, str]:
        from . import room
        return room.create_room(document, spec)

    @_guard
    def update_room(self, document: str, spec: dict[str, Any], moves: list[dict[str, Any]] = ()) -> dict[str, str]:
        from . import kitchen
        return kitchen.update_room(document, spec, list(moves))

    @_guard
    def delete_room(self, document: str) -> str:
        from . import room
        return room.delete_room(document)

    @_guard
    def inspect_room(self, document: str) -> dict[str, Any] | None:
        from . import room
        return room.inspect_room(document)

    @_guard
    def create_kitchen(self, document: str, room: dict[str, Any] | None,
                       units: list[dict[str, Any]], title: str = "Create kitchen") -> dict[str, Any]:
        from . import kitchen
        return kitchen.create_kitchen(document, room, units, title)

    @_guard
    def change_units(self, document: str, units: list[dict[str, Any]], title: str = "Fit run to wall") -> list[str]:
        from . import kitchen
        return kitchen.change_units(document, units, title)

    # Stage BP1: bound parts (boards sized and placed by the faces around them).
    @_guard
    def create_bound(self, document: str, spec: dict[str, Any], label: str | None = None,
                     keep_role: bool = False) -> dict[str, Any]:
        from . import bound
        return bound.create_bound(document, spec, label, keep_role)

    @_guard
    def update_bound(self, document: str, name: str, spec: dict[str, Any], label: str | None = None
                     ) -> dict[str, Any]:
        from . import bound
        return bound.update_bound(document, name, spec, label)

    @_guard
    def delete_bound(self, document: str, name: str) -> str:
        from . import bound
        return bound.delete_bound(document, name)

    @_guard
    def set_explode(self, document: str, name: str, settings: Any) -> dict[str, str]:
        """The exploded view settings of a cabinet (one Undo step; the parts stay as they are)."""
        from . import exploded
        return exploded.set_settings(document, name, settings)

    @_guard
    def rebuild_bound(self, document: str) -> int:
        from . import bound
        return bound.rebuild_bound(document)

    @_guard
    def inspect_bound(self, document: str) -> list[dict[str, Any]]:
        from . import bound
        return bound.inspect_bound(document)

    # Stage BP5: the workshop's own templates and boxes of faces.
    @_guard
    def create_from_template(self, document: str, plan: dict[str, Any], label: str | None = None) -> dict[str, Any]:
        from . import own_templates
        return own_templates.create(document, plan, label)

    @_guard
    def create_face_box(self, document: str, size: list[float], placement: dict[str, float] | None = None,
                        label: str | None = None, mode: str = "outer") -> dict[str, str]:
        from . import face_box
        return face_box.create_face_box(document, size, placement, label, mode)

    @_guard
    def update_face_box(self, document: str, name: str, size: list[float] | None = None,
                        placement: dict[str, float] | None = None, label: str | None = None,
                        mode: str | None = None, visible: bool | None = None) -> dict[str, Any]:
        from . import face_box
        return face_box.update_face_box(document, name, size, placement, label, mode, visible)

    @_guard
    def adopt_face_box(self, document: str, name: str, mode: str = "outer", label: str | None = None) -> dict[str, str]:
        """An object of the document (a parametric box) made a reference volume: one Undo step."""
        from . import face_box
        return face_box.adopt(document, name, mode, label)

    @_guard
    def delete_face_box(self, document: str, name: str) -> str:
        from . import face_box
        return face_box.delete_face_box(document, name)

    # --- the furniture canvas
    @_guard
    def board_boxes(self, document: str, names: list[str]) -> list[dict[str, Any]]:
        from . import canvas
        return canvas.board_boxes(document, names)

    @_guard
    def set_visible(self, document: str, names: list[str], visible: bool, replaced_by: str = "") -> None:
        from . import canvas
        canvas.set_visible(document, names, visible, replaced_by)

    @_guard
    def create_canvas(self, document: str, design: Any, label: str | None = None,
                      placement: dict[str, float] | None = None, attach: dict[str, str] | None = None,
                      like: str = "") -> dict[str, str]:
        from . import canvas
        return canvas.create_canvas(document, design, label, placement, attach, like)

    @_guard
    def change_canvas(self, document: str, name: str, design: Any, shift: float | None = None) -> dict[str, Any]:
        from . import canvas
        return canvas.change_canvas(document, name, design, shift)

    @_guard
    def delete_canvas(self, document: str, name: str) -> str:
        from . import canvas
        return canvas.delete_canvas(document, name)

    @_guard
    def scratch_document(self, source: str | None = None, path: Path | None = None) -> str:
        """Quality round (M2): a hidden throw-away copy for a check-only batch (see ``project.scratch_document``)."""
        return project.scratch_document(source, str(path.resolve()) if path is not None else None)

    @_guard
    def close_scratch(self, document: str) -> None:
        project.close_scratch(document)

    @_guard
    def reopen_document(self, document: str, path: Path) -> str:
        return project.reopen_document(document, str(path.resolve()))

    def active_document(self) -> str | None:
        import FreeCAD
        doc = FreeCAD.ActiveDocument
        return doc.Name if doc is not None else None
