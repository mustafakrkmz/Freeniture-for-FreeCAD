"""Hosting inside FreeCAD: the panel dock, the outputs tab, observers and language.

Only this module (and ``commands``) talks to FreeCAD's main window. One ``MobilyaApp`` lives for
the session; switching language rebuilds it and keeps the open project.
"""
import logging
from typing import Any

from mobilya import i18n
from mobilya.i18n import tr
from mobilya.ui.qt import QDockWidget, QMdiArea, QMdiSubWindow, Qt, QTimer

LOG = logging.getLogger("mobilya")
PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/Mobilya"
PANEL_DOCK = "MobilyaPanel"
FIRST_WIDTH = 460                       # px: the panel the very first time (nothing of it is cut)
CABINETS_DOCK = "MobilyaCabinets"      # November 2026: the project's cabinets and, under them, the product tree

_state: dict[str, Any] = {"app": None, "dock": None, "cabinets": None, "subwindow": None, "observers": None,
                          "muted": False}


def _main_window():
    import FreeCADGui
    return FreeCADGui.getMainWindow()


def _params():
    import FreeCAD
    return FreeCAD.ParamGet(PARAM_PATH)


def app():
    """The single controller, created on first use."""
    if _state["app"] is None:
        from mobilya.cad.local import LocalCad
        from mobilya.settings import Settings, configure_logging
        from mobilya.ui.app import MobilyaApp
        settings = Settings.default()
        configure_logging(settings)
        i18n.set_language(i18n.detect_language())
        _state["app"] = MobilyaApp(settings, LocalCad(), _main_window())
        _state["app"].view_hooks["select"] = select_in_view
        from formniture.cad import motif_store  # noqa: F401 - November 2026: patterns kept with the documents
        from mobilya.ui import bound_view
        _state["app"].view_hooks["bound_preview"] = bound_view.show       # stage BP2: marks of the click flow
        _state["app"].view_hooks["bound_hover"] = bound_view.show_hover   # November 2026: what is under the mouse
        from mobilya.ui import bound_hover
        _state["app"].view_hooks["bound_hover_track"] = bound_hover.track
        _state["app"].view_hooks["bound_select"] = select_objects
        from mobilya.ui import exploded_view
        _state["app"].view_hooks["exploded"] = exploded_view.show        # the live exploded view
        _state["app"].view_hooks["show_3d"] = show_3d_view                 # its preview brings the 3D view forward
        _state["app"].view_hooks["selection"] = selected_names             # reference volume: the object chosen
        from mobilya.ui import operation_view
        _state["app"].view_hooks["operation_preview"] = operation_view.show  # November 2026: machining preview
        _state["app"].view_hooks["formniture"] = _open_in_formniture        # November 2026: the door designer
        from mobilya.ui import commands
        _state["app"].view_hooks["holes_state"] = lambda on: commands.sync_checked(commands.DRILL, on)
    return _state["app"]


def _open_in_formniture(target) -> None:
    from formniture.ui import workbench as formniture
    formniture.open_target(target)


def show_panel() -> None:
    controller = app()
    window = _main_window()
    dock = _state["dock"]
    if dock is None:
        dock = QDockWidget(tr("Freeniture"), window)
        dock.setObjectName(PANEL_DOCK)
        dock.setWidget(controller.panel)
        window.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        _beside_the_tree(window, dock)
        _state["dock"] = dock
    dock.show()
    dock.raise_()
    show_cabinets(raise_it=False)


def _side_dock(key: str, name: str, title: str, widget):
    """A dock on the right, made once."""
    dock = _state[key]
    if dock is None:
        window = _main_window()
        dock = QDockWidget(title, window)
        dock.setObjectName(name)
        dock.setWidget(widget)
        window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        _state[key] = dock
    return dock


def show_cabinets(raise_it: bool = True) -> None:
    """November 2026: one window on the right of FreeCAD with the project's cabinets and, under them, the product tree
    (it may be moved, floated or closed; FreeCAD remembers where). It was two windows, one for each."""
    controller = app()
    cabinets = _side_dock("cabinets", CABINETS_DOCK, tr("Freeniture: cabinets and parts"), controller.cabinets_panel)
    cabinets.show()
    if raise_it:
        cabinets.raise_()


def _in_front(dock) -> bool:
    return dock is not None and dock.isVisible() and not dock.visibleRegion().isEmpty()


def toggle_cabinets() -> None:
    """The toolbar button of the cabinets' window: shows it, or hides it when it is already in front."""
    if _in_front(_state["cabinets"]):
        _state["cabinets"].hide()
        return
    show_cabinets()


def toggle_tree() -> None:
    """The product tree's own command: the cabinets' window in front with the tree shown; pressed again (the tree
    shown in front), the tree is hidden and the list of cabinets stays."""
    controller = app()
    shown = _in_front(_state["cabinets"]) and controller.tree_button.isChecked()
    show_cabinets()
    controller.show_product_tree(not shown)


def toggle_panel() -> None:
    """The toolbar button: shows the panel, or hides it when it is already open (a tab behind another dock that is
    not in front is brought forward instead)."""
    dock = _state["dock"]
    if dock is not None and dock.isVisible() and not dock.visibleRegion().isEmpty():
        dock.hide()
        return
    show_panel()


def show_outputs() -> None:
    """Drawings, holes, lists and costs in a full-size tab next to the 3D view."""
    controller = app()
    area = _main_window().findChild(QMdiArea)
    window = _state["subwindow"]
    if window is None or window.widget() is None:
        window = QMdiSubWindow()
        window.setWidget(controller.outputs)
        window.setWindowTitle(tr("Freeniture: drawings and lists"))
        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        area.addSubWindow(window)
        _state["subwindow"] = window
    window.showMaximized()
    # Closing the tab (its ×) hides the subwindow and the drawings and lists in it; showing the subwindow again
    # does not show them: without this the tab came back empty.
    controller.outputs.show()
    area.setActiveSubWindow(window)


def show_3d_view() -> None:
    controller = app()
    if not controller.document:
        return
    import FreeCAD
    import FreeCADGui
    gui_doc = FreeCADGui.getDocument(controller.document)
    views = gui_doc.mdiViewsOfType("Gui::View3DInventor") if gui_doc else []
    if views:
        # The view itself, not a window with the project's name in its title: "Mutfak" is in "Mutfak 2" too.
        FreeCADGui.getMainWindow().setActiveWindow(views[0])
        if FreeCAD.ActiveDocument is None or FreeCAD.ActiveDocument.Name != controller.document:
            FreeCAD.setActiveDocument(controller.document)


# --- observers --------------------------------------------------------------------------
class _DocumentObserver:
    """Refresh the panel after changes made outside it: FreeCAD Undo/Redo, switching projects, saving
    from FreeCAD, and Freeniture objects deleted, renamed or edited in the tree or the property view.

    Changes made by the panel itself (it is busy then) are ignored: the panel reads the project back
    after its own operations anyway, and a second refresh would only cost time."""

    # Properties of Freeniture's objects that a user can change outside the panel and the panel shows.
    WATCHED = {"Label", "Placement", "Length", "Width", "Height", "PanelMaterial"}

    def __init__(self) -> None:
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self._refresh)

    def _schedule(self) -> None:
        controller = _state["app"]
        if controller is not None and controller._busy:
            return
        self.timer.start()

    @staticmethod
    def _ours(obj) -> bool:
        return any(hasattr(obj, prop) for prop in ("FurnitureKind", "FurnitureRole", "FurnitureOwner"))

    def _refresh(self) -> None:
        controller = _state["app"]
        if controller is None or controller._busy:
            return
        import FreeCAD
        active = FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None
        if active != controller.document:
            controller.follow_document(active)
        else:  # same project: Undo, Redo, save, an edit outside the panel or a re-activation
            controller.refresh()

    def slotActivateDocument(self, doc):  # noqa: N802 - FreeCAD API
        self._schedule()

    def slotDeletedDocument(self, doc):  # noqa: N802
        self._schedule()

    def slotUndoDocument(self, doc):  # noqa: N802
        self._forget()
        self._schedule()

    def slotRedoDocument(self, doc):  # noqa: N802
        self._forget()
        self._schedule()

    @staticmethod
    def _forget() -> None:
        controller = _state["app"]
        if controller is not None:
            controller.forget_native_moves()

    def slotFinishSaveDocument(self, doc, filename):  # noqa: N802
        self._schedule()

    def slotDeletedObject(self, obj):  # noqa: N802
        if self._ours(obj):
            self._schedule()

    def slotRelabelObject(self, obj):  # noqa: N802
        if self._ours(obj):
            self._schedule()

    def slotChangedObject(self, obj, prop):  # noqa: N802
        if prop in self.WATCHED and self._ours(obj) or getattr(obj, "FurnitureKind", "").endswith("_parameters"):
            if prop == "Placement" and getattr(obj, "FurnitureOwner", ""):
                self._moved(obj)
            self._schedule()

    @staticmethod
    def _moved(obj) -> None:
        """Stage O2: a Freeniture board moved in FreeCAD; its expressions may put it back at the next recompute."""
        controller = _state["app"]
        role = getattr(obj, "FurnitureRole", "")
        if controller is None or controller._busy or not role or "::" in role:
            return
        base = obj.Placement.Base
        controller.note_native_move(obj.FurnitureOwner, role, (base.x, base.y, base.z))


class _SelectionObserver:
    """Clicking a board in the 3D view or the tree selects its cabinet in the panel and opens "This part" (stage O2);
    several parts of one cabinet (Ctrl+click) change together. Clicking the cabinet itself shows its steps. While the
    bound part page is shown, every click goes to it with the picked point (stage BP2: a click into a space)."""

    def __init__(self) -> None:
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(40)          # one page for a whole Ctrl+click or box selection
        self.timer.timeout.connect(self._selected)
        self.last: tuple = ("", "", None)   # the last click: object, sub-element, picked point (world, mm)

    def addSelection(self, document, name, element, point):  # noqa: N802 - FreeCAD API
        controller = _state["app"]
        if controller is None or document != controller.document or _state["muted"]:
            return
        try:
            picked = tuple(float(v) for v in point)[:3] if point is not None and element else None
        except (TypeError, ValueError):
            picked = None
        self.last = (name or "", element or "", picked if picked and len(picked) == 3 else None)
        self.timer.start()

    def setSelection(self, document):  # noqa: N802
        self.addSelection(document, "", "", None)

    def _selected(self) -> None:
        controller = _state["app"]
        if controller is None or not controller.document or _state["muted"]:
            return
        picks = selected_objects(controller.document)
        clicks = getattr(getattr(controller, "bound", None), "clicks", None)
        if clicks is not None and clicks.wants_clicks():        # stage BP2: the bound part page takes the click
            if picks or self.last[2] is not None:
                clicks.view_clicked(picks, self.last)
            return
        if not picks:
            return
        owners = list(dict.fromkeys(owner for owner, _ in picks))
        owner = owners[0]
        roles = [role for found, role in picks if found == owner and role]
        if not any(c["name"] == owner for c in (controller.project or {}).get("cabinets", [])):
            if controller.show_hosted_board(owner):              # placed in a cabinet: one of its parts
                return
            bound = getattr(controller, "bound", None)          # stage BP1: a bound part or one of its boards
            if bound is not None:
                bound.select_part(owner)
            return
        if not roles:                       # the cabinet itself: its steps
            controller.close_part_page()
            controller.select_cabinet(owner)
            return
        if controller.select_parts(owner, roles):
            if len(owners) > 1:
                controller._message(tr("Parts of one cabinet at a time: {name} is shown.", name=owner), False)
            controller.show_clicked_hole(roles, self.last[2] if len(picks) == 1 else None)


def selected_objects(document: str) -> list[tuple[str, str]]:
    """(owner, role) of every selected Freeniture object; role "" for a cabinet or piece itself. A click in the 3D view
    selects the cabinet's App::Part with the clicked board in the sub-element path; the board is resolved from it."""
    import FreeCADGui
    picks = []
    for selection in FreeCADGui.Selection.getSelectionEx("", 0):
        if selection.DocumentName != document:
            continue
        top = selection.Object
        for sub in selection.SubElementNames or ("",):
            obj = top
            if sub:
                try:
                    found = top.getSubObject(sub, 1)
                except Exception:  # noqa: BLE001 - an odd path: take the top object
                    found = None
                obj = found if found is not None and hasattr(found, "PropertiesList") else top
            owner = getattr(obj, "FurnitureOwner", "")
            if owner:
                picks.append((owner, getattr(obj, "FurnitureRole", "")))
            elif getattr(obj, "FurnitureKind", "") in ("cabinet", "solid_furniture", "bound_part"):
                picks.append((obj.Name, ""))
    return picks


def select_in_view(document: str, owner: str, roles: tuple[str, ...]) -> None:
    """Select the parts of "This part" again after a change (their drilled cuts are made anew), without the
    selection observer opening the page a second time."""
    import FreeCAD
    import FreeCADGui
    from mobilya.services.part_editor import target
    doc = FreeCAD.getDocument(document)
    root = doc.getObject(owner)
    if root is None:
        return
    from mobilya.cad import holes
    from mobilya.cad.cabinets import _spec
    spec = _spec(root)
    wanted = set(roles)
    _state["muted"] = True
    try:
        FreeCADGui.Selection.clearSelection()
        for obj in holes.shown_objects(root):
            found = target(spec, obj.FurnitureRole)
            if found is not None and found.role in wanted:
                FreeCADGui.Selection.addSelection(doc.Name, obj.Name)
    finally:
        _state["muted"] = False


def selected_names(document: str) -> list[str]:
    """The FreeCAD names of the objects selected in a document (3D view or tree)."""
    import FreeCADGui
    return [obj.Name for obj in FreeCADGui.Selection.getSelection(document)]


def select_objects(document: str, names: tuple[str, ...]) -> None:
    """Select these objects in 3D (stage BP2: every copy of a bound part; none clears the selection), without the
    selection observer taking it as a click."""
    import FreeCADGui
    _state["muted"] = True
    try:
        FreeCADGui.Selection.clearSelection()
        for name in names:
            FreeCADGui.Selection.addSelection(document, name)
    finally:
        _state["muted"] = False


def install_observers() -> None:
    if _state["observers"] is not None:
        return
    import FreeCAD
    import FreeCADGui
    observers = (_DocumentObserver(), _SelectionObserver())
    FreeCAD.addDocumentObserver(observers[0])
    FreeCADGui.Selection.addObserver(observers[1])
    _state["observers"] = observers


# --- FreeCAD's own panels ---------------------------------------------------------------------
def _beside_the_tree(window: Any, dock: Any) -> None:
    """December 2026: FreeCAD's Model tree stays open beside Freeniture, so the panel is a tab in the same place instead
    of sharing the height of the screen with it."""
    for name in ("Model", "Combo View"):
        tree = window.findChild(QDockWidget, name)
        if tree is not None and not tree.isFloating() \
                and window.dockWidgetArea(tree) == Qt.DockWidgetArea.LeftDockWidgetArea:
            window.tabifyDockWidget(tree, dock)
            return


def _open_wide_once() -> None:
    """December 2026: FreeCAD gives a new dock its narrowest width, where some of the panel's texts are cut; the very
    first time, the panel opens as wide as it needs. Whoever has used Freeniture before keeps the width they have, and
    from then on FreeCAD remembers it."""
    params = _params()
    if params.GetBool("PanelOpened", False):
        return
    params.SetBool("PanelOpened", True)
    if params.GetString("ToolbarLayout", ""):           # not the first time: only the note is new
        return

    def widen() -> None:
        window, dock = _main_window(), _state["dock"]
        if dock is None or dock.isFloating() or not dock.isVisible():
            return
        width = min(FIRST_WIDTH, window.width() // 3)           # the 3D view keeps its room on a small screen
        if dock.width() < width:
            window.resizeDocks([dock], [width], Qt.Orientation.Horizontal)
    QTimer.singleShot(0, widen)                                 # once FreeCAD has laid its window out


def _show_what_was_hidden() -> None:
    """Until December 2026 a "simple interface" hid FreeCAD's panels and toolbars, and FreeCAD remembered them as hidden
    for every workbench. Whoever had it gets them back, once."""
    from mobilya.ui.qt import QToolBar
    params = _params()
    if "SimpleMode" not in (params.GetBools() or []):
        return
    was_on = params.GetBool("SimpleMode", True)
    params.RemBool("SimpleMode")
    if not was_on:
        return
    window = _main_window()
    for kind, names in ((QDockWidget, ("Model", "Tasks", "Combo View")),
                        (QToolBar, ("File", "View", "Structure", "Help"))):
        for widget in window.findChildren(kind):
            if widget.objectName() in names:
                widget.show()


TOOLBAR_LAYOUT = 1         # one more when the toolbars' order changes: everybody gets the new order, once


def _arrange_toolbars() -> None:
    """FreeCAD remembers where every toolbar stood, by name, so a new order of ours never showed for whoever used
    Freeniture before (December 2026: "Help" stood before "Design"). Once per order (and language: the names change
    with it) ours are put in line; after that they stay where the user drags them. Toolbars taken out of the top
    row, and everybody else's, are left alone."""
    from mobilya.ui import commands
    from mobilya.ui.qt import QToolBar
    params, wanted = _params(), f"{TOOLBAR_LAYOUT}:{i18n.language()}"
    if params.GetString("ToolbarLayout", "") == wanted:
        return
    try:
        import FreeCAD
        window = _main_window()
        bars = {bar.objectName(): bar for bar in window.findChildren(QToolBar)}
        top = [name for name in (commands.toolbar_name(title) for title, _ in commands.shown_toolbars())
               if name in bars and not bars[name].isFloating()
               and window.toolBarArea(bars[name]) == Qt.ToolBarArea.TopToolBarArea]
        saved = FreeCAD.ParamGet("User parameter:Tux/PersistentToolbars/User/MobilyaWorkbench")
        if saved.GetBool("Saved", False):
            saved.SetString("Top", commands.toolbar_order(saved.GetString("Top", ""), top))
        for name in top:
            window.addToolBar(Qt.ToolBarArea.TopToolBarArea, bars[name])
        if top:
            params.SetString("ToolbarLayout", wanted)
    except Exception:  # noqa: BLE001 - the order is a convenience: the workbench opens either way
        LOG.exception("The toolbars could not be put in order")


# --- language ---------------------------------------------------------------------------------
def set_language(code: str) -> None:
    """Switch language at once: rebuild the controller around the same project."""
    i18n.save_preference(code)
    i18n.set_language(code)
    rebuild()


def rebuild() -> None:
    """Build the panel and the outputs again around the same project (language or, stage F, the unit changed)."""
    old = _state["app"]
    document = old.document if old else None
    if old is not None:
        old.ask_to_save_prices()
    _state["app"] = None
    dock, window = _state["dock"], _state["subwindow"]
    controller = app()
    if dock is not None:
        dock.setWindowTitle(tr("Freeniture"))
        dock.setWidget(controller.panel)
    if _state["cabinets"] is not None:
        _state["cabinets"].setWindowTitle(tr("Freeniture: cabinets and parts"))
        _state["cabinets"].setWidget(controller.cabinets_panel)
    if window is not None:
        window.setWidget(controller.outputs)
        window.setWindowTitle(tr("Freeniture: drawings and lists"))
    if old is not None:
        old.panel.deleteLater()
        old.outputs.deleteLater()
        old.cabinets_panel.deleteLater()
    if document:
        controller.follow_document(document)


# --- workbench lifecycle -------------------------------------------------------------------
def activated() -> None:
    install_observers()
    _show_what_was_hidden()
    _open_wide_once()                   # before the toolbars: they leave the note of a first time
    _arrange_toolbars()
    show_panel()
    from mobilya.ui import xray
    xray.install_shift_pick()           # Shift+click: the solid behind the one under the cursor
    xray.restore()                      # a remembered X-Ray comes back on
    import FreeCAD
    controller = app()
    active = FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None
    if active and active != controller.document:
        controller.follow_document(active)


def deactivated() -> None:
    if _state["dock"] is not None:
        _state["dock"].hide()
    if _state["cabinets"] is not None:
        _state["cabinets"].hide()
    if _state["app"] is not None:
        _state["app"].ask_to_save_prices()
