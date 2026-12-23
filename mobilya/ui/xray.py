"""X-Ray, Smart X-Ray and Select Through in the 3D view (October 2026): visual only, by FreeCAD's own means.

- **X-Ray**: the visible solids of the furniture (cabinets, canvases, bound parts and plain FreeCAD
  solids) become ~75 % transparent; pressed again, every object gets its own transparency back (a part at 30 % gets 30
  %). Hidden objects, reference volumes, the room, sketches and datums are left alone; an ``App::Link`` shows the
  object it links, which is changed once. Only ``ViewObject.Transparency`` changes: nothing of the model, its
  materials, colours, production data or geometry. Before a save the values are put back and after it the mode goes
  on, so no file keeps them. The choice is remembered (also after FreeCAD is closed): it stays on through rebuilds,
  new holes and parts, commands and other documents, and is put on the new objects a moment after each change.
- **Smart X-Ray**: the parts between the camera and the selection become ~80 % transparent, the selection keeps its
  own look (FreeCAD highlights it). The parts in the way are found with FreeCAD's own picking
  (``View3DInventor.getObjectsInfo``) at a few points of the selection, again when the selection changes and when the
  camera has stopped moving (a light timer, nothing on every mouse move).
- **Select Through**: FreeCAD 1.1's Clarify Selection when FreeCAD has it. Otherwise (FreeCAD 1.0) the next click in
  the 3D view lists everything under the cursor, front to back, by FreeCAD's picking; the object, face, edge or vertex
  chosen is selected through ``Gui.Selection.addSelection`` with its point, so the bound part and canvas pages take it
  like any click.
- **Shift+click** (in the Freeniture workbench): the solid behind the one under the cursor is selected, a whole part,
  not a face; Shift+click again at the same place goes one further back (and round to the front).
- What Shift+click or Select Through picks behind other parts is seen: the parts in front of it are ~80 % transparent
  until the selection changes (the same record, so their own values come back).

The parts Smart X-Ray or a pick behind made see-through also let a click through (in the Freeniture workbench): a
click or Ctrl+click that lands on one of them selects the first part behind it that is seen, so a Ctrl+click on a
second shelf behind a see-through door adds the shelf, not the door. FreeCAD's own click is put right after it
(``ViewObject.Selectable`` cannot do it: FreeCAD 1.0 picks a cabinet's parts through the cabinet). X-Ray alone keeps
every part clickable (everything is see-through there).

Both clicks are taken on the button going down: FreeCAD's navigation styles keep the release from the scene graph.
The work waits until the button is up again (FreeCAD's own click is done, a menu is not picked by the release).

The two transparency modes share one record of the original values (``Layers``): either can be on alone or both.
"""
from typing import Any

from mobilya.i18n import tr
from mobilya.ui.qt import QCursor, QMenu, QTimer

XRAY = 75                               # % transparency of X-Ray
SMART = 80                              # % of the parts in front of the selection
SKIPPED_KINDS = ("face_box", "room", "drawing_source")      # reference volumes, the room, drawing helpers
PASS_THROUGH = ("smart", "peek")        # the layers whose see-through parts let a click through
SKIPPED_TYPES = ("Part::Part2DObject", "Part::Datum", "PartDesign::Body", "App::Origin", "App::Line", "App::Plane")
CAMERA_TICK = 300                       # ms: how often Smart X-Ray looks whether the camera moved
CLARIFY = "ClarifySelection"            # FreeCAD 1.1's command name contains this
PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/Mobilya"
REMEMBERED = "XRay"                     # the remembered X-Ray choice
SETTLE = 150                            # ms after the last change before X-Ray is put on the new objects again


# ------------------------------------------------------------------------------------------------ which objects
def _key(obj: Any) -> tuple[str, str]:
    return obj.Document.Name, obj.Name


def _shown(obj: Any) -> bool:
    """Visible itself and in every group above it (a part of a hidden cabinet is not shown)."""
    view = getattr(obj, "ViewObject", None)
    if view is None or not view.Visibility:
        return False
    seen = set()
    parent = obj.getParentGroup() if hasattr(obj, "getParentGroup") else None
    parent = parent or (obj.getParentGeoFeatureGroup() if hasattr(obj, "getParentGeoFeatureGroup") else None)
    while parent is not None and parent.Name not in seen:
        seen.add(parent.Name)
        parent_view = getattr(parent, "ViewObject", None)
        if parent_view is not None and not parent_view.Visibility:
            return False
        parent = parent.getParentGroup() or parent.getParentGeoFeatureGroup()
    return True


def eligible(obj: Any) -> bool:
    """A real solid whose look X-Ray may change (not a helper, a reference or something without a body)."""
    view = getattr(obj, "ViewObject", None)
    if view is None or "Transparency" not in view.PropertiesList:
        return False
    if getattr(obj, "FurnitureKind", "") in SKIPPED_KINDS or any(obj.isDerivedFrom(t) for t in SKIPPED_TYPES):
        return False
    shape = getattr(obj, "Shape", None)
    return shape is not None and not shape.isNull() and bool(shape.Solids)


def resolved(obj: Any) -> Any:
    """The object whose transparency shows: a link's linked object."""
    if obj is not None and obj.isDerivedFrom("App::Link"):
        target = obj.getLinkedObject(True)
        return target if target is not None and target is not obj else None
    return obj


def xray_targets(doc: Any) -> dict[tuple[str, str], Any]:
    """Every shown solid of the document once (links resolved)."""
    found = {}
    for obj in doc.Objects:
        if not _shown(obj):
            continue
        target = resolved(obj)
        if target is not None and eligible(target):
            found[_key(target)] = target
    return found


# ------------------------------------------------------------------------------------------------ the record
class Layers:
    """The transparency each mode asks for, over the objects' own values kept once (restored exactly)."""

    def __init__(self) -> None:
        self.original: dict[tuple[str, str], int] = {}
        self.layers: dict[str, dict[tuple[str, str], int]] = {"xray": {}, "smart": {}, "peek": {}, "bands": {}}
        self.exempt: set[tuple[str, str]] = set()      # the selection under Smart X-Ray keeps its own value
        self.saving = False

    def set(self, layer: str, values: dict[tuple[str, str], int], exempt: set | None = None) -> None:
        self.layers[layer] = dict(values)
        if layer == "smart":
            self.exempt = set(exempt or ())
        self.apply()

    def clear(self) -> None:
        self.layers = {name: {} for name in self.layers}
        self.exempt = set()
        self.apply()

    def wanted(self) -> dict[tuple[str, str], int]:
        result: dict[tuple[str, str], int] = {}
        for values in self.layers.values():
            for key, value in values.items():
                result[key] = max(result.get(key, 0), value)
        for key in self.exempt:
            result.pop(key, None)
        return result

    def apply(self) -> None:
        import FreeCAD
        wanted = {} if self.saving else self.wanted()
        for key in list(self.original):
            if key not in wanted:
                view = _view_of(FreeCAD, key)
                if view is not None and view.Transparency != self.original[key]:
                    view.Transparency = self.original[key]
                del self.original[key]
        for key, value in wanted.items():
            view = _view_of(FreeCAD, key)
            if view is None:
                continue
            own = self.original.setdefault(key, int(view.Transparency))
            target = max(own, value)
            if view.Transparency != target:
                view.Transparency = target

    def through(self) -> frozenset[tuple[str, str]]:
        """The see-through parts a click goes through (Smart X-Ray's and a pick behind's)."""
        return frozenset(key for name in PASS_THROUGH for key in self.layers[name] if key not in self.exempt)

    def forget(self, document: str) -> None:
        """A closed document: its values go with it."""
        self.original = {k: v for k, v in self.original.items() if k[0] != document}
        self.layers = {name: {k: v for k, v in values.items() if k[0] != document}
                       for name, values in self.layers.items()}
        self.exempt = {k for k in self.exempt if k[0] != document}


def _view_of(FreeCAD: Any, key: tuple[str, str]) -> Any:
    try:
        doc = FreeCAD.getDocument(key[0])
    except Exception:  # noqa: BLE001 - a closed document
        return None
    obj = doc.getObject(key[1]) if doc is not None else None
    return getattr(obj, "ViewObject", None) if obj is not None else None


_state: dict[str, Any] = {"layers": None, "xray": "", "smart": "", "observers": None, "timer": None, "camera": "",
                          "moving": False, "pick": None, "behind": None, "shift_hooked": False, "peek": None,
                          "wanted": None, "again": None}
SHIFT_PROPERTY = "mobilyaShiftPick"      # a 3D view's window already has the Shift+click callback
SAME_PLACE = 4                           # px: a Shift+click this close to the last one goes one further back


def layers() -> Layers:
    if _state["layers"] is None:
        _state["layers"] = Layers()
    return _state["layers"]


def _sync(command: str, on: bool) -> None:
    """The toolbar button shows the mode's state also when it ended by itself (a document closed)."""
    try:
        import FreeCADGui
        for action in FreeCADGui.Command.get(command).getAction():
            if action.isCheckable() and action.isChecked() != on:
                action.blockSignals(True)
                action.setChecked(on)
                action.blockSignals(False)
    except Exception:  # noqa: BLE001 - no GUI, an older FreeCAD
        pass


# ------------------------------------------------------------------------------------------------ X-Ray
def xray_on() -> bool:
    return bool(_state["xray"])


def xray_wanted() -> bool:
    """The X-Ray the user chose (remembered between sessions), whether a document shows it now or not."""
    if _state["wanted"] is None:
        try:
            import FreeCAD
            _state["wanted"] = bool(FreeCAD.ParamGet(PARAM_PATH).GetBool(REMEMBERED, False))
        except Exception:  # noqa: BLE001 - outside FreeCAD
            _state["wanted"] = False
    return bool(_state["wanted"])


def _remember(on: bool) -> None:
    _state["wanted"] = on
    try:
        import FreeCAD
        FreeCAD.ParamGet(PARAM_PATH).SetBool(REMEMBERED, on)
    except Exception:  # noqa: BLE001
        pass


def set_xray(on: bool) -> bool:
    """X-Ray on (the active document's furniture) or off (every value back), and remembered; returns the state."""
    _install()
    _remember(on)
    return _show_xray(on)


def _show_xray(on: bool) -> bool:
    import FreeCAD
    doc = FreeCAD.ActiveDocument
    if on and doc is not None:
        _state["xray"] = doc.Name
        layers().set("xray", {key: XRAY for key in xray_targets(doc)})
    else:
        _state["xray"] = ""
        layers().set("xray", {})
    _sync("Mobilya_XRay", xray_wanted())
    return xray_on()


def restore() -> None:
    """At the start of the workbench: a remembered X-Ray comes back on the active document (and every one after)."""
    try:
        _install()
    except Exception:  # noqa: BLE001 - no GUI
        return
    if xray_wanted():
        _show_xray(True)


def _again() -> None:
    """A moment after a change: X-Ray (when wanted) on the active document's objects as they are now, new ones too;
    Smart X-Ray looks again."""
    timer = _state["again"]
    if timer is None:
        timer = _state["again"] = QTimer()
        timer.setSingleShot(True)
        timer.setInterval(SETTLE)
        timer.timeout.connect(_reapply)
    timer.start()


def _reapply() -> None:
    if xray_wanted() and not layers().saving:
        _show_xray(True)
    if smart_on():
        update_smart()


# ------------------------------------------------------------------------------------------------ Smart X-Ray
def smart_on() -> bool:
    return bool(_state["smart"])


def set_smart(on: bool) -> bool:
    import FreeCAD
    _install()
    doc = FreeCAD.ActiveDocument
    _state["smart"] = doc.Name if on and doc is not None else ""
    timer = _state["timer"]
    if smart_on():
        if timer is None:
            timer = _state["timer"] = QTimer()
            timer.setInterval(CAMERA_TICK)
            timer.timeout.connect(_camera_tick)
        _state["camera"], _state["moving"] = "", False
        timer.start()
        update_smart()
    else:
        if timer is not None:
            timer.stop()
        layers().set("smart", {})
    _sync("Mobilya_SmartXRay", smart_on())
    return smart_on()


def _active_view() -> Any:
    import FreeCADGui
    gui = FreeCADGui.ActiveDocument
    view = gui.activeView() if gui is not None else None
    return view if view is not None and hasattr(view, "getObjectsInfo") else None


def _camera_tick() -> None:
    """Recompute only once the camera has stopped: moving, it is only noted."""
    view = _active_view()
    if view is None or not smart_on():
        return
    try:
        camera = view.getCamera()
    except Exception:  # noqa: BLE001
        return
    if camera != _state["camera"]:
        _state["camera"], _state["moving"] = camera, True
    elif _state["moving"]:
        _state["moving"] = False
        update_smart()


def _leaf(parent: Any, subname: str) -> Any:
    """The object a picked sub-element path ends in (``Door_2.Edge1`` of a cabinet: Door_2)."""
    path = subname.rsplit(".", 1)[0] + "." if "." in subname else ""
    try:
        found = parent.getSubObject(path, 1) if path else parent
    except Exception:  # noqa: BLE001
        found = None
    return found if found is not None and hasattr(found, "PropertiesList") else parent


def _picked_object(info: dict) -> Any:
    import FreeCAD
    parent = info.get("ParentObject")
    if parent is not None and info.get("SubName"):
        return resolved(_leaf(parent, info["SubName"]))
    doc = FreeCAD.getDocument(info["Document"])
    return resolved(doc.getObject(info["Object"]))


def _depth(view: Any, info: dict) -> float:
    direction = view.getViewDirection()
    return float(info["x"]) * direction[0] + float(info["y"]) * direction[1] + float(info["z"]) * direction[2]


def _selected() -> list[tuple[Any, Any]]:
    """(object, global shape of what is selected) of the selection."""
    import FreeCADGui
    found = []
    for selection in FreeCADGui.Selection.getSelectionEx("", 0):
        top = selection.Object
        for sub in selection.SubElementNames or ("",):
            obj = resolved(_leaf(top, sub)) if sub else resolved(top)
            try:
                shape = top.getSubObject(sub, 0) if sub else top.Shape
            except Exception:  # noqa: BLE001
                shape = None
            if obj is not None and shape is not None and not shape.isNull():
                found.append((obj, shape))
    return found


def occluders(view: Any, selection: list[tuple[Any, Any]]) -> set[tuple[str, str]]:
    """The objects in front of the selection, seen from the camera: at its middle and eight points of its box drawn
    in, every object FreeCAD picks nearer to the camera than the selection itself."""
    import FreeCAD
    chosen = {_key(obj) for obj, _ in selection}
    found: set[tuple[str, str]] = set()
    for _, shape in selection:
        box = shape.BoundBox
        centre = box.Center
        points = [centre] + [FreeCAD.Vector(centre.x + (x - centre.x) * 0.7, centre.y + (y - centre.y) * 0.7,
                                            centre.z + (z - centre.z) * 0.7)
                             for x in (box.XMin, box.XMax) for y in (box.YMin, box.YMax) for z in (box.ZMin, box.ZMax)]
        for point in points:
            screen = view.getPointOnScreen(point)
            infos = view.getObjectsInfo((int(screen[0]), int(screen[1]))) or []
            picked = [(info, _picked_object(info)) for info in infos]
            mine = [_depth(view, info) for info, obj in picked if obj is not None and _key(obj) in chosen]
            if not mine:
                continue
            nearest = min(mine)
            for info, obj in picked:
                if obj is not None and _key(obj) not in chosen and _depth(view, info) < nearest - 1e-6 and \
                        eligible(obj):
                    found.add(_key(obj))
    return found


def update_smart() -> None:
    """Smart X-Ray after a selection or a camera move."""
    if not smart_on():
        return
    view = _active_view()
    selection = _selected() if view is not None else []
    if not selection:
        layers().set("smart", {})
        return
    layers().set("smart", {key: SMART for key in occluders(view, selection)},
                 exempt={_key(obj) for obj, _ in selection})


# ------------------------------------------------------------------------------------------------ Select Through
def clarify_command() -> str:
    """FreeCAD 1.1's own Clarify Selection command ("" when this FreeCAD has none)."""
    import FreeCADGui
    return next((name for name in FreeCADGui.listCommands() if CLARIFY in name), "")


def pick_entries(view: Any, position: tuple[int, int]) -> list[dict]:
    """Everything FreeCAD picks under a point of the view, nearest first: per object its whole part, then its faces,
    edges and vertices there; each with what ``Gui.Selection.addSelection`` takes."""
    infos = sorted(view.getObjectsInfo((int(position[0]), int(position[1]))) or [], key=lambda i: _depth(view, i))
    entries: list[dict] = []
    seen = set()
    for info in infos:
        parent = info.get("ParentObject")
        top = parent.Name if parent is not None else info["Object"]
        subname = info.get("SubName") or info.get("Component", "")
        path = subname.rsplit(".", 1)[0] + "." if "." in subname else ""
        obj = _picked_object(info)
        label = obj.Label if obj is not None else info["Object"]
        point = (float(info["x"]), float(info["y"]), float(info["z"]))
        whole = (info["Document"], top, path)
        if whole not in seen:
            seen.add(whole)
            entries.append({"document": info["Document"], "object": top, "sub": path, "point": point,
                            "text": tr("{part} (whole part)", part=label), "kind": "object", "label": label,
                            "solid": obj is not None and eligible(obj)})
        if (info["Document"], top, subname) not in seen and info.get("Component"):
            seen.add((info["Document"], top, subname))
            component = info["Component"]
            kind = next((k for k in ("Face", "Edge", "Vertex") if component.startswith(k)), "")
            number = component[len(kind):]
            names = {"Face": tr("Face {number}", number=number), "Edge": tr("Edge {number}", number=number),
                     "Vertex": tr("Vertex {number}", number=number)}
            entries.append({"document": info["Document"], "object": top, "sub": subname, "point": point,
                            "text": f"    {label} · {names.get(kind, component)}", "kind": kind.lower() or "object"})
    return entries


def select_entry(entry: dict) -> None:
    """Select a listed object or sub-element as a click would (its point too: the bound part and canvas pages take
    the space in front of a face from it)."""
    import FreeCADGui
    FreeCADGui.Selection.clearSelection()
    x, y, z = entry["point"]
    FreeCADGui.Selection.addSelection(entry["document"], entry["object"], entry["sub"], x, y, z)


def select_through() -> str:
    """The command: FreeCAD's Clarify Selection, or the next click lists what is under it. Returns what happened:
    "clarify" | "armed" | "" (no 3D view)."""
    import FreeCADGui
    name = clarify_command()
    if name:
        FreeCADGui.runCommand(name)
        return "clarify"
    view = _active_view()
    if view is None:
        return ""
    _disarm()
    callback = view.addEventCallback("SoMouseButtonEvent", _clicked)
    escape = view.addEventCallback("SoKeyboardEvent", _key_pressed)
    _state["pick"] = (view, callback, escape)
    _message(tr("Select Through: click where you want to select; everything under the cursor is listed, front to "
                "back. Esc cancels."))
    return "armed"


def _disarm() -> None:
    armed = _state["pick"]
    _state["pick"] = None
    if armed is None:
        return
    view, callback, escape = armed
    for kind, function in (("SoMouseButtonEvent", callback), ("SoKeyboardEvent", escape)):
        try:
            view.removeEventCallback(kind, function)
        except Exception:  # noqa: BLE001 - the view was closed
            pass


def _key_pressed(event: dict) -> None:
    if event.get("Key") == "ESCAPE" and event.get("State") == "DOWN":
        QTimer.singleShot(0, _disarm)
        _message("")


def _after_release(function, tries: int = 150) -> None:
    """Run once the mouse button is up again (at most ~3 s later)."""
    from mobilya.ui.qt import QApplication, Qt
    if QApplication.mouseButtons() != Qt.NoButton and tries > 0:
        QTimer.singleShot(20, lambda: _after_release(function, tries - 1))
    else:
        function()


def _clicked(event: dict) -> None:
    if event.get("Button") != "BUTTON1" or event.get("State") != "DOWN" or _state["pick"] is None:
        return
    view = _state["pick"][0]
    position = tuple(event["Position"])
    QTimer.singleShot(0, _disarm)              # not from inside the view's own callback
    QTimer.singleShot(0, lambda: _after_release(lambda: choose_at(view, position)))


def choose_at(view: Any, position: tuple[int, int], chosen: int | None = None) -> dict | None:
    """The list of what is under the point; the entry picked (``chosen`` for a test, else a menu at the cursor)."""
    entries = pick_entries(view, position)
    _message("")
    if not entries:
        _message(tr("Nothing under the cursor."))
        return None
    if chosen is None:
        menu = QMenu()
        actions = [menu.addAction(entry["text"]) for entry in entries]
        picked = menu.exec_(QCursor.pos()) if hasattr(menu, "exec_") else menu.exec(QCursor.pos())
        if picked is None:
            return None
        chosen = actions.index(picked)
    entry = entries[chosen]
    select_entry(entry)
    _peek(entries[:chosen], entry)
    return entry


def solids_at(view: Any, position: tuple[int, int]) -> list[dict]:
    """The solid parts under a point of the view, nearest first (one entry each, whole parts): those with a face
    there, not a part whose edge only lies within FreeCAD's pick radius beside the cursor."""
    entries = pick_entries(view, position)
    faced = {(e["document"], e["object"], e["sub"].rsplit(".", 1)[0] + "." if "." in e["sub"] else "")
             for e in entries if e["kind"] == "face"}
    return [e for e in entries if e["kind"] == "object" and e["solid"] and (e["document"], e["object"], e["sub"]) in faced]


def select_behind(view: Any, position: tuple[int, int]) -> dict | None:
    """Shift+click: the solid behind the front one; again at the same place, the next one back (then the front
    again). Selected as a whole part with its point, like a click on it."""
    solids = solids_at(view, position)
    if not solids:
        return None
    last = _state["behind"]
    same = last is not None and last[0] == solids[0]["document"] and \
        abs(last[1][0] - position[0]) <= SAME_PLACE and abs(last[1][1] - position[1]) <= SAME_PLACE
    index = (last[2] + 1 if same else 1) % len(solids)
    entry = solids[index]
    select_entry(entry)
    _peek(solids[:index], entry)
    _state["behind"] = (entry["document"], tuple(position), index)
    _message(tr("{part} selected ({number} of {count} under the cursor). Shift+click again for the one behind.",
                part=entry["label"], number=index + 1, count=len(solids)))
    return entry


def install_shift_pick() -> None:
    """Shift+click selects the solid behind, in every 3D view (each view once, when its window is activated)."""
    import FreeCADGui
    from mobilya.ui.qt import QMdiArea
    window = FreeCADGui.getMainWindow()
    area = window.findChild(QMdiArea) if window is not None else None
    if area is not None and not _state["shift_hooked"]:
        area.subWindowActivated.connect(lambda *_: _hook_active_view())
        _state["shift_hooked"] = True
    _hook_active_view()


def _hook_active_view() -> None:
    import FreeCADGui
    from mobilya.ui.qt import QMdiArea
    view = _active_view()
    area = FreeCADGui.getMainWindow().findChild(QMdiArea)
    window = area.activeSubWindow() if area is not None else None
    if view is None or window is None or window.property(SHIFT_PROPERTY):
        return
    view.addEventCallback("SoMouseButtonEvent", _shift_clicked)
    window.setProperty(SHIFT_PROPERTY, True)


def _shift_clicked(event: dict) -> None:
    """Every left click of a hooked view: Shift selects the part behind; a click on a see-through part goes through."""
    if event.get("Button") != "BUTTON1" or event.get("State") != "DOWN" or _state["pick"] is not None:
        return
    shift, ctrl = bool(event.get("ShiftDown")), bool(event.get("CtrlDown"))
    if (shift and ctrl) or (not shift and not layers().through()):
        return
    import FreeCADGui
    workbench = FreeCADGui.activeWorkbench()
    if workbench is None or workbench.name() != "MobilyaWorkbench":       # other workbenches keep their clicks
        return
    view = _active_view()
    position = tuple(event["Position"])
    if view is None:
        return
    if shift:
        QTimer.singleShot(0, lambda: _after_release(lambda: select_behind(view, position)))  # after FreeCAD's click
    else:
        QTimer.singleShot(0, lambda: _after_release(lambda: click_through(view, position, ctrl)))


def click_through(view: Any, position: tuple[int, int], add: bool) -> dict | None:
    """A click (``add``: a Ctrl+click) that landed on a see-through part: what FreeCAD selected on the see-through
    parts is taken back, and the face of the first part behind them that is seen is selected (added, or taken away
    when it was selected and ``add``). None when the click landed on a part that is seen (FreeCAD's own stands)."""
    import FreeCADGui
    through = layers().through()
    entries = pick_entries(view, position)
    first = next((e for e in entries if e["kind"] == "object"), None)
    hit = _entry_object(first) if first is not None else None
    if hit is None or _key(hit) not in through:
        return None
    for selection in FreeCADGui.Selection.getSelectionEx("", 0):
        for subname in selection.SubElementNames:
            obj = resolved(_leaf(selection.Object, subname))
            if obj is not None and _key(obj) in through:
                FreeCADGui.Selection.removeSelection(selection.Object.Document.Name, selection.Object.Name, subname)
    target = None
    for entry in entries:
        obj = _entry_object(entry) if entry["kind"] == "face" else None
        if obj is not None and _key(obj) not in through and eligible(obj):
            target = entry
            break
    if target is None:
        return None
    chosen = {(s.Object.Document.Name, s.Object.Name, n) for s in FreeCADGui.Selection.getSelectionEx("", 0)
              for n in s.SubElementNames}
    if add and (target["document"], target["object"], target["sub"]) in chosen:
        FreeCADGui.Selection.removeSelection(target["document"], target["object"], target["sub"])
        return target
    if not add:
        FreeCADGui.Selection.clearSelection()
    x, y, z = target["point"]
    FreeCADGui.Selection.addSelection(target["document"], target["object"], target["sub"], x, y, z)
    return target


def _entry_object(entry: dict) -> Any:
    import FreeCAD
    try:
        top = FreeCAD.getDocument(entry["document"]).getObject(entry["object"])
    except Exception:  # noqa: BLE001 - a closed document
        return None
    return resolved(_leaf(top, entry["sub"])) if top is not None else None


def _peek(front: list[dict], entry: dict) -> None:
    """The parts in front of what was picked become see-through until the selection changes."""
    _install()
    chosen = _entry_object(entry)
    keys = {}
    for other in front:
        obj = _entry_object(other)
        if obj is not None and chosen is not None and _key(obj) != _key(chosen) and eligible(obj):
            keys[_key(obj)] = SMART
    _state["peek"] = _key(chosen) if keys else None
    layers().set("peek", keys)


def end_peek() -> None:
    _state["peek"] = None
    layers().set("peek", {})


def _selection_settled() -> None:
    """The picked part no longer selected: the parts in front of it look as before. Smart X-Ray follows too."""
    if _state["peek"] is not None and _state["peek"] not in {_key(obj) for obj, _ in _selected()}:
        end_peek()
    update_smart()


def _message(text: str) -> None:
    try:
        from mobilya.ui import workbench
        app = workbench.app()
        if text:
            app._message(text, True)
    except Exception:  # noqa: BLE001 - no panel
        pass


# ------------------------------------------------------------------------------------------------ observers
class _DocumentObserver:
    """A remembered X-Ray follows the active document and every change of it (rebuilt parts, new holes and objects);
    Smart X-Ray and a pick end with their document; a save never stores their values."""

    def slotActivateDocument(self, doc):  # noqa: N802 - FreeCAD API
        name = doc.Name if doc is not None else ""
        if _state["xray"] and _state["xray"] != name:
            _show_xray(False)                       # the other document gets its own values back
        if xray_wanted() and name:
            _again()
        if smart_on() and _state["smart"] != name:
            set_smart(False)
        if _state["peek"] is not None and _state["peek"][0] != name:
            end_peek()

    def slotRecomputedDocument(self, doc):  # noqa: N802
        if xray_wanted() or smart_on():
            _again()

    def slotCreatedObject(self, obj):  # noqa: N802
        if xray_wanted():
            _again()

    def slotDeletedDocument(self, doc):  # noqa: N802
        name = doc.Name
        if _state["xray"] == name:
            _state["xray"] = ""                     # still wanted: the next document shows it
        if _state["smart"] == name:
            _state["smart"] = ""
            if _state["timer"] is not None:
                _state["timer"].stop()
            _sync("Mobilya_SmartXRay", False)
        if _state["peek"] is not None and _state["peek"][0] == name:
            _state["peek"] = None
        layers().forget(name)

    def slotStartSaveDocument(self, doc, _path):  # noqa: N802
        record = layers()
        if record.original:
            record.saving = True
            record.apply()

    def slotFinishSaveDocument(self, doc, _path):  # noqa: N802
        record = layers()
        if record.saving:
            record.saving = False
            record.apply()                              # "Show edge bands" keeps its see-through boards here too
            if xray_wanted():
                _show_xray(True)
            update_smart()


class _SelectionObserver:
    """Smart X-Ray and a picked part's see-through front follow the selection (a moment later: one update for a whole
    Ctrl+click or box selection)."""

    def __init__(self) -> None:
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(120)
        self.timer.timeout.connect(_selection_settled)

    def _changed(self, *_args) -> None:
        if smart_on() or _state["peek"] is not None:
            self.timer.start()

    addSelection = removeSelection = setSelection = clearSelection = _changed  # noqa: N815 - FreeCAD API


def _install() -> None:
    if _state["observers"] is not None:
        return
    import FreeCAD
    import FreeCADGui
    observers = (_DocumentObserver(), _SelectionObserver())
    FreeCAD.addDocumentObserver(observers[0])
    FreeCADGui.Selection.addObserver(observers[1])
    _state["observers"] = observers


__all__ = ["Layers", "XRAY", "SMART", "choose_at", "clarify_command", "eligible", "end_peek", "install_shift_pick",
           "click_through", "occluders", "pick_entries", "select_behind", "select_entry", "select_through", "set_smart", "set_xray",
           "restore", "smart_on", "solids_at", "update_smart", "xray_on", "xray_targets", "xray_wanted"]
