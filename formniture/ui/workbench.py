"""Hosting Formniture inside FreeCAD: its dock, the round trip with Freeniture, loose doors, the 3D preview.

The round trip: Freeniture's "This part" asks ``open_target`` for a front; the Formniture workbench opens on it;
"Apply" writes the front's ``design`` exception through Freeniture's own command layer (``MobilyaApp.change_parts_of``,
one Undo step, refused with the domain's reason) and goes back to Freeniture with the front's page open. "Back to
Freeniture" leaves everything as it was. Only this module (and ``commands``) talks to FreeCAD's main window.
"""
import logging
from typing import Any

from mobilya.i18n import tr
from mobilya.ui.qt import QDockWidget, Qt

LOG = logging.getLogger("mobilya")
PANEL_DOCK = "FormniturePanel"
WORKBENCH = "FormnitureWorkbench"
FREENITURE = "MobilyaWorkbench"
LOOSE_KIND = "door"
_state: dict[str, Any] = {"panel": None, "dock": None, "pending": None, "observer": None, "returning": False}


def _main_window():
    import FreeCADGui
    return FreeCADGui.getMainWindow()


def panel():
    """The single panel, created on first use."""
    if _state["panel"] is None:
        from mobilya.settings import Settings
        from formniture.ui.panel import FormniturePanel
        widget = FormniturePanel(Settings.default().data_dir)
        widget.prefs_source = lambda: _freeniture().prefs        # one machine profile for both workbenches
        widget.profile_saver = lambda profile: _freeniture().set_machine_profile(profile)
        widget.apply_requested.connect(apply)
        widget.remove_requested.connect(lambda: apply("", False))
        widget.back_requested.connect(back)
        widget.loose_requested.connect(loose_door)
        widget.preview_changed.connect(preview)
        _state["panel"] = widget
    return _state["panel"]


def show_panel() -> None:
    window = _main_window()
    dock = _state["dock"]
    if dock is None:
        dock = QDockWidget("Formniture", window)
        dock.setObjectName(PANEL_DOCK)
        dock.setWidget(panel())
        window.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        _state["dock"] = dock
    dock.show()
    dock.raise_()


def toggle_panel() -> None:
    dock = _state["dock"]
    if dock is not None and dock.isVisible() and not dock.visibleRegion().isEmpty():
        dock.hide()
        return
    show_panel()


def _freeniture():
    from mobilya.ui import workbench as freeniture
    return freeniture.app()


# --- the round trip -----------------------------------------------------------------------------
def open_target(target: Any) -> None:
    """Edit this front (``services.session.Target``) in Formniture: the workbench opens on it."""
    import FreeCADGui
    _state["pending"] = target
    if FreeCADGui.activeWorkbench().name() == WORKBENCH:
        _take_pending()
    else:
        FreeCADGui.activateWorkbench(WORKBENCH)


def _take_pending() -> None:
    target = _state["pending"]
    _state["pending"] = None
    if target is not None:
        panel().set_target(target)
        show_panel()


def edit_selected() -> bool:
    """Formniture's own command: edit the Freeniture front (or the loose Formniture door) selected in the 3D view."""
    import FreeCAD
    import FreeCADGui
    from formniture.services.session import Target, target_from
    for selection in FreeCADGui.Selection.getSelectionEx("", 0):
        obj = selection.Object
        for sub in selection.SubElementNames or ("",):
            found = obj.getSubObject(sub, 1) if sub else obj
            found = found if found is not None and hasattr(found, "PropertiesList") else obj
            if getattr(found, "FormnitureKind", "") == LOOSE_KIND:
                panel().set_target(_loose_target(found))
                return True
            owner, role = getattr(found, "FurnitureOwner", ""), getattr(found, "FurnitureRole", "")
            if owner and role:
                from mobilya.cad.cabinets import _spec
                from mobilya.domain.cabinet import FRAME_ROLE
                doc = FreeCAD.getDocument(selection.DocumentName)
                root = doc.getObject(owner)
                role = role.split("::")[0]
                frame = FRAME_ROLE.fullmatch(role)
                role = frame.group(1) if frame else role
                try:
                    target = target_from(_spec(root), doc.Name, owner, root.Label, role)
                except ValueError as exc:
                    _say(str(exc), False)
                    return False
                panel().set_target(target)
                return True
    panel().set_target(Target())
    return False


def _say(text: str, ok: bool) -> None:
    widget = panel()
    widget.status.setObjectName("hint" if ok else "error")
    widget.status.setText(text)
    widget.status.setStyleSheet("")
    status = getattr(_main_window(), "statusBar", None)
    if callable(status):
        status().showMessage(text, 8000)


def _last_message(app: Any) -> str:
    lines = app.log.toPlainText().splitlines() if hasattr(app, "log") else []
    if not lines:
        return ""
    line = lines[-1]
    return line.split(" ", 2)[2] if line.count(" ") >= 2 else line


def apply(text: str, everywhere: bool = False) -> bool:
    """Write the design on the front (``text`` "": take it off) through Freeniture, then go back there."""
    from formniture.services.session import apply_changes
    from formniture.ui import view3d
    target = panel().target
    if not target.linked:
        return False
    changes, skipped = apply_changes(target, text, everywhere)
    app = _freeniture()
    if app.document != target.document:
        app.follow_document(target.document)
    if app.selected != target.cabinet:
        app.select_cabinet(target.cabinet)
    view3d.clear()
    if text:                            # November 2026: the document carries the own patterns the design names
        import FreeCAD
        from formniture.cad import motif_store
        motif_store.store(FreeCAD.getDocument(target.document), text)
    title = "Formniture design" if text else "Take the Formniture design off"     # Freeniture's Undo names
    if not app.change_parts_of(target.cabinet, changes, title):
        _say(_last_message(app) or tr("The design could not be applied."), False)
        preview(panel().machining)
        return False
    note = tr("Not on {fronts}: the design does not fit them.", fronts=", ".join(skipped)) if skipped else ""
    _return_to_freeniture(target, note)
    return True


def back() -> None:
    """Leave the design as it was and go back to the front in Freeniture."""
    from formniture.ui import view3d
    view3d.clear()
    target = panel().target
    _return_to_freeniture(target if target.linked else None, "")


def _return_to_freeniture(target: Any, note: str) -> None:
    import FreeCADGui
    _state["returning"] = True
    try:
        FreeCADGui.activateWorkbench(FREENITURE)
    finally:
        _state["returning"] = False
    if target is None:
        return
    app = _freeniture()
    if app.selected == target.cabinet:
        app.show_part_page([target.role])
    if note:
        app._message(note, False)


# --- loose doors --------------------------------------------------------------------------------
def _loose_target(obj: Any) -> Any:
    from formniture.services.session import Target
    return Target(document=obj.Document.Name, size=(float(obj.DoorWidth), float(obj.DoorHeight),
                                                    float(obj.DoorThickness)),
                  text=obj.FormnitureDesign, loose=obj.Name)


def loose_door(text: str, size: tuple) -> bool:
    """Add a loose door to the active document (or update the one being edited): one Undo step."""
    import FreeCAD
    from formniture.domain.build import build
    from formniture.domain.design import parse
    from formniture.ui import view3d
    if not text:
        return False
    machining = build(parse(text), *size)
    target = panel().target
    doc = FreeCAD.getDocument(target.document) if target.loose else (FreeCAD.ActiveDocument or
                                                                    FreeCAD.newDocument("Formniture"))
    view3d.clear()
    obj = doc.getObject(target.loose) if target.loose else None
    doc.openTransaction(tr("Update the Formniture door") if obj is not None else tr("Add a Formniture door"))
    try:
        if obj is None:
            obj = doc.addObject("Part::Feature", "FormnitureDoor")
            for name, kind in (("FormnitureKind", "App::PropertyString"), ("FormnitureDesign", "App::PropertyString"),
                               ("DoorWidth", "App::PropertyLength"), ("DoorHeight", "App::PropertyLength"),
                               ("DoorThickness", "App::PropertyLength")):
                obj.addProperty(kind, name, "Formniture")
            obj.FormnitureKind = LOOSE_KIND
            obj.setEditorMode("FormnitureKind", 1)
        obj.FormnitureDesign = text
        obj.DoorWidth, obj.DoorHeight, obj.DoorThickness = size
        from formniture.cad import motif_store
        motif_store.store(doc, text)    # November 2026: the own patterns it names go with the document
        obj.Shape = view3d.door_shape(machining)
        from formniture.domain.catalog import shown_name
        name = parse(text).name
        obj.Label = tr("Door: {name}", name=shown_name(name)) if name else tr("Formniture door")
        doc.recompute()
        doc.commitTransaction()
    except Exception:
        doc.abortTransaction()
        raise
    if obj.ViewObject is not None:
        obj.ViewObject.ShapeColor = (0.92, 0.86, 0.76)
    panel().set_target(_loose_target(obj))
    _say(tr("The door is in the document; Edit ▸ Undo takes it back."), True)
    return True


# --- the 3D preview -----------------------------------------------------------------------------
def preview(machining: Any) -> None:
    from formniture.ui import view3d
    target = panel().target
    if machining is None:
        view3d.clear()
        return
    try:
        if target.linked:
            box, shown = view3d.front_objects(target.document, target.cabinet, target.role)
            if box is None:
                view3d.clear()
                return
            view3d.show(target.document, shown.Name, box.getGlobalPlacement(), machining, target.front)
        elif target.loose:
            import FreeCAD
            obj = FreeCAD.getDocument(target.document).getObject(target.loose)
            if obj is not None:
                view3d.show(target.document, obj.Name, obj.getGlobalPlacement(), machining)
    except Exception:  # noqa: BLE001 - a preview only
        LOG.exception("Formniture preview")


# --- workbench lifecycle ------------------------------------------------------------------------
def activated() -> None:
    from mobilya import i18n
    from mobilya.ui import workbench as freeniture
    i18n.set_language(i18n.detect_language())
    if freeniture.simple_mode_enabled() and freeniture._state["hidden"] is None:
        freeniture.set_simple_mode(True)          # Freeniture's simple mode: FreeCAD's expert panels stay hidden
    show_panel()
    if _state["pending"] is not None:
        _take_pending()
    elif not panel().target.linked and not panel().target.loose:
        edit_selected()


def deactivated() -> None:
    from mobilya.ui import workbench as freeniture
    from formniture.ui import view3d
    view3d.clear()
    hidden = freeniture._state["hidden"]
    if hidden is not None:                        # as Freeniture leaves it: the next workbench shows them again
        for widget in hidden:
            widget.show()
        freeniture._state["hidden"] = None
    if _state["dock"] is not None:
        _state["dock"].hide()


__all__ = ["activated", "apply", "back", "deactivated", "edit_selected", "loose_door", "open_target", "panel",
           "preview", "show_panel", "toggle_panel"]
