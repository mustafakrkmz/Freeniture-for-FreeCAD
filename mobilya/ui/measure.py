"""Quick measuring in the 3D view (November 2026), for people who do not know FreeCAD.

- **Cabinet size** (``show_sizes``): the selected cabinet's outside width, depth and height (every cabinet's when none
  is selected) as three dimension lines beside it in the 3D view and in the panel's messages; pressed again, they go.
- **Tape measure** (``set_tape``): click a point, move (a dashed tape follows the cursor with its
  length), click the second point: the distance stays drawn and the panel says how long it is and how much along X, Y
  and Z. The points snap: an end point of an edge (green), its middle (cyan), a point on an edge
  (red), a point on a face (blue); a tape running along an axis is drawn in that axis' colour. A new click starts the
  next distance; Esc, a right click or the button again ends the tool and takes its lines away.
- **Axis lock** (November 2026): Right/Left arrow or X locks the tape to X, Up/Down arrow or Y to Y, Page Up/Down or
  Z to Z (on the screen: sideways, back and forth as in a plan, up and down); the same axis' key again releases it.
  The second point is then held on the line through the first one along that axis (the snapped point projected on
  it), only that direction is measured, and the tape, a guide line along the axis and the label say which axis.
  Holding Shift locks it to the axis the tape runs most along while it is held. The lock stays for the next
  distances until it is released or the tool ends.

Nothing of the model changes: the lines are a layer of the view (Coin), the clicks do not select. FreeCAD GUI only; the
geometry and the texts are ``services.measure``.
"""
import logging
from typing import Any

from mobilya.i18n import tr
from mobilya.services import measure as M

LOG = logging.getLogger("mobilya")
TAPE_COMMAND = "Mobilya_Tape"
TEXT_COLOUR = (0.10, 0.16, 0.24)
SIZE_COLOUR = (0.13, 0.36, 0.56)
GUIDE_COLOUR = (0.45, 0.45, 0.45)           # the dotted line from the cursor's point to its place on the locked axis
# November 2026: the axis lock: the Coin key names and the axis each one locks; Shift held: the nearest axis
LOCK_KEYS = {"RIGHT_ARROW": "X", "LEFT_ARROW": "X", "X": "X", "UP_ARROW": "Y", "DOWN_ARROW": "Y", "Y": "Y",
             "PAGE_UP": "Z", "PAGE_DOWN": "Z", "Z": "Z"}
SHIFT_KEYS = ("LEFT_SHIFT", "RIGHT_SHIFT")

_sizes: dict[str, Any] = {"node": None, "graph": None, "key": ""}


def _coin():
    from pivy import coin
    return coin


def _view(document: str):
    from mobilya.ui.bound_view import _view as view_of
    return view_of(document)


def _line(coin: Any, points: list, colour: tuple, width: float = 2.0, dashed: bool = False,
          pattern: int = 0x0F0F) -> Any:
    group = coin.SoSeparator()
    base = coin.SoBaseColor()
    base.rgb.setValue(*colour)
    group.addChild(base)
    style = coin.SoDrawStyle()
    style.lineWidth.setValue(width)
    if dashed:
        style.linePattern.setValue(pattern)
    group.addChild(style)
    coordinates = coin.SoCoordinate3()
    coordinates.point.setValues(0, len(points), [list(p) for p in points])
    group.addChild(coordinates)
    lines = coin.SoLineSet()
    lines.numVertices.setValue(len(points))
    group.addChild(lines)
    return group


def _text(coin: Any, at: tuple, text: str, colour: tuple = TEXT_COLOUR, size: int = 15) -> Any:
    group = coin.SoSeparator()
    move = coin.SoTranslation()
    move.translation.setValue(*at)
    group.addChild(move)
    base = coin.SoBaseColor()
    base.rgb.setValue(*colour)
    group.addChild(base)
    font = coin.SoFont()
    font.size.setValue(size)
    group.addChild(font)
    node = coin.SoText2()
    node.string.setValue(text.replace("·", "-"))         # Coin's 2D text lacks some signs
    node.justification = coin.SoText2.CENTER
    group.addChild(node)
    return group


def _marker(coin: Any, at: tuple, colour: tuple) -> Any:
    group = coin.SoSeparator()
    base = coin.SoBaseColor()
    base.rgb.setValue(*colour)
    group.addChild(base)
    coordinates = coin.SoCoordinate3()
    coordinates.point.setValues(0, 1, [list(at)])
    group.addChild(coordinates)
    marker = coin.SoMarkerSet()
    marker.markerIndex = coin.SoMarkerSet.CIRCLE_FILLED_9_9
    group.addChild(marker)
    return group


def _ticks(start: tuple, end: tuple, axis: str) -> list[list]:
    """Two short strokes across the ends of a dimension line (upright for a flat line, along X for an upright one)."""
    across = (0.0, 0.0, 25.0) if axis != "Z" else (25.0, 0.0, 0.0)
    return [[tuple(p[i] - across[i] for i in range(3)), tuple(p[i] + across[i] for i in range(3))]
            for p in (start, end)]


# ---------------------------------------------------------------------------------------------- cabinet size
def sizes_shown() -> bool:
    return _sizes["node"] is not None


def hide_sizes() -> None:
    node, graph = _sizes["node"], _sizes["graph"]
    if node is not None and graph is not None:
        try:
            graph.removeChild(node)
        except Exception:  # noqa: BLE001 - the view went with its document
            pass
    _sizes.update(node=None, graph=None, key="")


def size_models(app: Any) -> list[dict]:
    """The cabinets to measure: the selected one, else every cabinet of the project."""
    selected = app._selected_model() if hasattr(app, "_selected_model") else None
    return [selected] if selected is not None else list((app.project or {}).get("cabinets", []))


def size_lines(models: list[dict]) -> list[tuple[str, list]]:
    """(the cabinet's label and size, its dimension lines) of every cabinet that can be read."""
    from mobilya.domain.cabinet import Cabinet
    result = []
    for model in models:
        try:
            cabinet = Cabinet.of(model["parameters"])
        except (KeyError, TypeError, ValueError):
            continue
        name = model.get("label") or model.get("name", "")
        result.append((f"{name}: {M.size_text(*M.size(cabinet))}", M.dimensions(cabinet, model.get("placement"))))
    return result


def show_sizes(app: Any) -> str:
    """The cabinet size: drawn beside the cabinet(s) and said in the panel; pressed again while the same cabinets are
    shown, it goes (another cabinet chosen, or one changed: drawn again)."""
    import json
    models = size_models(app)
    key = json.dumps([(m.get("name"), m.get("parameters"), m.get("placement")) for m in models], default=str,
                     sort_keys=True)
    if sizes_shown():
        same = _sizes["key"] == key
        hide_sizes()
        if same:
            return ""
    found = size_lines(models)
    if not found:
        message = tr("There is no cabinet to measure yet.")
        app._message(message, False)
        return message
    view = _view(app.document) if getattr(app, "document", None) else None
    if view is not None:
        try:
            coin = _coin()
            layer = coin.SoAnnotation()
            for _, lines in found:
                for line in lines:
                    layer.addChild(_line(coin, [line.start, line.end], SIZE_COLOUR, 2.0))
                    for tick in _ticks(line.start, line.end, line.axis):
                        layer.addChild(_line(coin, tick, SIZE_COLOUR, 2.0))
                    layer.addChild(_text(coin, line.at, line.text, SIZE_COLOUR))
            graph = view.getSceneGraph()
            graph.addChild(layer)
            _sizes.update(node=layer, graph=graph, key=key)
        except Exception:  # noqa: BLE001 - no Coin: the panel still says the sizes
            LOG.info("The cabinet sizes could not be drawn", exc_info=True)
    message = "; ".join(text for text, _ in found)
    app._message(message, True)
    return message


# ---------------------------------------------------------------------------------------------- the tape
class Tape:
    """The tape measure on one document's 3D view."""

    def __init__(self, app: Any, document: str, view: Any):
        self._state(app, document, view)
        coin = _coin()
        self.root = coin.SoAnnotation()         # drawn over the model
        self.kept = coin.SoSeparator()          # the distances measured
        self.live = coin.SoSeparator()          # the tape following the cursor, the snap marker
        self.root.addChild(self.kept)
        self.root.addChild(self.live)
        self.graph = view.getSceneGraph()
        self.graph.addChild(self.root)

    def _state(self, app: Any, document: str, view: Any) -> None:
        """What the tape knows besides its drawing (tests start a tape without Coin from here)."""
        self.app, self.document, self.view = app, document, view
        self.first: tuple | None = None
        self.done: list[tuple] = []             # (a, b) of the distances measured
        self.hover: tuple | None = None         # (point, kind) under the cursor
        self.callbacks: list[tuple] = []
        self.lock = ""                          # November 2026: the axis locked with a key ("X", "Y", "Z")
        self.shift = False                      # Shift held: the nearest axis while no axis is locked
        self.held: set[str] = set()             # lock keys down (a key held down repeats: it toggles once)

    # ------------------------------------------------------------------ events
    def listen(self) -> None:
        coin = _coin()
        for kind, handler in ((coin.SoMouseButtonEvent, self._button), (coin.SoLocation2Event, self._moved),
                              (coin.SoKeyboardEvent, self._key)):
            self.callbacks.append((kind, self.view.addEventCallbackPivy(kind.getClassTypeId(), handler)))

    def close(self) -> None:
        for kind, callback in self.callbacks:
            try:
                self.view.removeEventCallbackPivy(kind.getClassTypeId(), callback)
            except Exception:  # noqa: BLE001 - the view went with its document
                pass
        self.callbacks = []
        try:
            self.graph.removeChild(self.root)
        except Exception:  # noqa: BLE001
            pass

    def _button(self, node: Any) -> None:
        coin = _coin()
        event = node.getEvent()
        if event.getState() != coin.SoButtonEvent.DOWN:
            if event.getButton() in (coin.SoMouseButtonEvent.BUTTON1, coin.SoMouseButtonEvent.BUTTON2):
                node.setHandled()
            return
        if event.getButton() == coin.SoMouseButtonEvent.BUTTON1:
            node.setHandled()                   # a click measures, it does not select
            self.shift = _shift_down(event)
            kept = _selection()
            self.click(tuple(event.getPosition().getValue()))
            from mobilya.ui.qt import QTimer
            QTimer.singleShot(0, lambda: _restore(kept))       # whatever the view selected on its own goes
        elif event.getButton() == coin.SoMouseButtonEvent.BUTTON2:
            node.setHandled()
            set_tape(False)

    def _moved(self, node: Any) -> None:
        event = node.getEvent()
        self.shift = _shift_down(event)
        self.move(tuple(event.getPosition().getValue()))

    def _key(self, node: Any) -> None:
        coin = _coin()
        event = node.getEvent()
        if coin.SoKeyboardEvent.isKeyPressEvent(event, coin.SoKeyboardEvent.ESCAPE):
            node.setHandled()
            set_tape(False)
            return
        name = _key_name(coin, event.getKey())
        if name and self.key(name, event.getState() == coin.SoButtonEvent.DOWN):
            node.setHandled()                   # an arrow key locks the axis, it does not move the view

    # ------------------------------------------------------------------ the axis lock
    def key(self, name: str, down: bool) -> bool:
        """A key (its Coin name) pressed or let go: an axis key locks that axis or, its axis locked already, releases
        it; Shift held locks the nearest axis. True when the key was the tape's (the view must not use it)."""
        if name in SHIFT_KEYS:
            if self.shift != down:
                self.shift = down
                self._draw_live()
                if down and not self.lock and self.first is not None:
                    _status(tr("Shift held: the tape keeps to the axis it runs most along."))
            return False                        # Shift stays the view's too (its navigation uses it)
        axis = LOCK_KEYS.get(name)
        if not axis:
            return False
        if not down:
            self.held.discard(name)
            return True
        if name in self.held:                   # the key repeating while held down
            return True
        self.held.add(name)
        self.set_lock("" if self.lock == axis else axis)
        return True

    def set_lock(self, axis: str) -> None:
        """Lock the tape to an axis ("" releases it); the tape is drawn again and the status bar says it."""
        self.lock = axis if axis and axis in M.AXES else ""
        self._draw_live()
        _status(self.lock_text())

    def lock_text(self) -> str:
        if self.lock:
            return tr("Axis lock: {axis} — press the same key again to release it.", axis=self.lock)
        return tr("Axis lock released: the tape measures in any direction.")

    def axis_for(self, point: tuple) -> str:
        """The axis a second point at ``point`` is held to: the locked one, else with Shift held the one the tape
        runs most along; "" for none."""
        if self.lock:
            return self.lock
        if self.shift and self.first is not None:
            return M.dominant(self.first, point)
        return ""

    # ------------------------------------------------------------------ picking
    def pick(self, position: tuple) -> tuple | None:
        """(point, kind) a click at this pixel takes, snapped; None over empty space."""
        try:
            info = self.view.getObjectInfo((int(position[0]), int(position[1])))
        except Exception:  # noqa: BLE001 - the view is going away
            return None
        if not info:
            return None
        picked = tuple(float(info.get(key, 0.0)) for key in ("x", "y", "z"))
        shape = _element(info)
        ends, middles, edges, kind = [], [], [], "face"
        if shape is not None:
            import FreeCAD
            ends = [tuple(v.Point) for v in shape.Vertexes]
            for edge in shape.Edges:
                if edge.Length < 1e-6:
                    continue
                first, last = edge.ParameterRange
                middles.append(tuple(edge.valueAt((first + last) / 2)))
                edges.append(lambda p, e=edge: _nearest(e, FreeCAD.Vector(*p)))
            if str(info.get("Component", "")).startswith("Vertex") and ends:
                return min(ends, key=lambda p: M.distance(p, picked)), "end"
            if str(info.get("Component", "")).startswith("Edge"):
                kind = "edge"
        return M.snap(position, picked, ends, middles, edges, self._on_screen, kind)

    def _on_screen(self, point: tuple) -> tuple[float, float]:
        import FreeCAD
        x, y = self.view.getPointOnScreen(FreeCAD.Vector(*point))
        return float(x), float(y)

    # ------------------------------------------------------------------ measuring
    def move(self, position: tuple) -> None:
        self.hover = self.pick(position)
        self._draw_live()

    def click(self, position: tuple) -> str:
        """A click: the first point, or the second (the distance is kept and said); "" over empty space."""
        found = self.pick(position)
        if found is None:
            return ""
        point, kind = found
        if self.first is None:
            self.first = point
            self.hover = found
            self._draw_live()
            text = tr("Tape: first point ({kind}); click the second point.", kind=M.kind_text(kind))
            _status(text + (" " + self.lock_text() if self.lock else ""))
            return ""
        axis = self.axis_for(point)
        a, b = self.first, M.locked(self.first, point, axis)
        self.first = None
        self.done.append((a, b))
        self._keep(a, b, axis)
        self._draw_live()
        message = tr("Distance: {reading}", reading=M.reading(a, b, axis))
        self.app._message(message, True)
        _status(message)
        return message

    def _keep(self, a: tuple, b: tuple, axis: str = "") -> None:
        coin = _coin()
        colour = M.AXIS_COLOURS[axis or M.along(a, b)]
        self.kept.addChild(_line(coin, [a, b], colour, 3.0))
        for point in (a, b):
            self.kept.addChild(_marker(coin, point, colour))
        self.kept.addChild(_text(coin, tuple((p + q) / 2 for p, q in zip(a, b)), M.label(a, b)))

    def _draw_live(self) -> None:
        coin = _coin()
        self.live.removeAllChildren()
        if self.hover is not None:
            point, kind = self.hover
            self.live.addChild(_marker(coin, point, M.COLOURS[kind]))
            if self.first is not None:
                axis = self.axis_for(point)
                end = M.locked(self.first, point, axis)
                colour = M.AXIS_COLOURS[axis or M.along(self.first, end)]
                if axis:                        # the axis lock: a dotted guide along the axis, the cursor's point to it
                    self.live.addChild(_line(coin, list(M.axis_guide(self.first, end, axis)), colour, 1.0,
                                             dashed=True, pattern=0x3333))
                    if M.distance(point, end) > M.ALONG_MM:
                        self.live.addChild(_line(coin, [point, end], GUIDE_COLOUR, 1.0, dashed=True, pattern=0x3333))
                    self.live.addChild(_marker(coin, end, colour))
                self.live.addChild(_line(coin, [self.first, end], colour, 3.0 if axis else 2.0, dashed=True))
                self.live.addChild(_text(coin, tuple((p + q) / 2 for p, q in zip(self.first, end)),
                                         M.label(self.first, end, axis)))
        if self.first is not None:
            self.live.addChild(_marker(coin, self.first, M.COLOURS["end"]))


def _key_name(coin: Any, key: Any) -> str:
    """The Coin name of a key the tape uses ("RIGHT_ARROW", "X", "LEFT_SHIFT" ...), "" for any other key."""
    for name in (*LOCK_KEYS, *SHIFT_KEYS):
        if getattr(coin.SoKeyboardEvent, name, None) == key:
            return name
    return ""


def _shift_down(event: Any) -> bool:
    try:
        return bool(event.wasShiftDown())
    except Exception:  # noqa: BLE001 - an event without the modifier state
        return False


def _nearest(edge: Any, point: Any) -> tuple:
    """The point of an edge nearest to a point."""
    try:
        import Part
        _, pairs, _ = edge.distToShape(Part.Vertex(point))
        return tuple(pairs[0][0])
    except Exception:  # noqa: BLE001 - a degenerate edge
        return tuple(edge.Vertexes[0].Point)


def _element(info: dict) -> Any:
    """The vertex, edge or face under the cursor (in the project's axes), or None."""
    try:
        import FreeCAD
        doc = FreeCAD.getDocument(info.get("Document"))
    except Exception:  # noqa: BLE001
        return None
    parent = info.get("ParentObject")
    parent = doc.getObject(parent) if isinstance(parent, str) else parent
    sub = info.get("SubName", "") or ""
    try:
        if parent is not None and sub:
            shape = parent.getSubObject(sub)
            if shape is not None and not shape.isNull():
                return shape
    except Exception:  # noqa: BLE001 - an odd path: the object's own shape below
        pass
    obj = info.get("Object")
    obj = doc.getObject(obj) if isinstance(obj, str) else obj
    component = info.get("Component", "")
    try:
        element = obj.Shape.getElement(component).copy()
        element.Placement = obj.getGlobalPlacement().multiply(obj.Placement.inverse()).multiply(element.Placement)
        return element
    except Exception:  # noqa: BLE001
        return None


def _selection() -> list:
    """The FreeCAD selection as (document, object, sub-elements)."""
    try:
        import FreeCADGui
        return [(item.DocumentName, item.ObjectName, tuple(item.SubElementNames))
                for item in FreeCADGui.Selection.getSelectionEx("", 0)]
    except Exception:  # noqa: BLE001 - no GUI
        return []


def _restore(kept: list) -> None:
    """The selection as it was before a measuring click."""
    try:
        import FreeCADGui
        if _selection() == kept:
            return
        FreeCADGui.Selection.clearSelection()
        for document, name, subs in kept:
            for sub in subs or ("",):
                FreeCADGui.Selection.addSelection(document, name, sub)
    except Exception:  # noqa: BLE001
        pass


def _status(text: str) -> None:
    try:
        import FreeCADGui
        FreeCADGui.getMainWindow().statusBar().showMessage(text, 8000)
    except Exception:  # noqa: BLE001 - no main window (tests)
        pass


_tape: dict[str, Any] = {"tool": None}


def tape() -> "Tape | None":
    return _tape["tool"]


def set_tape(on: bool) -> bool:
    """Start the tape measure on the project's 3D view, or end it (its lines go)."""
    tool = _tape["tool"]
    if tool is not None:
        tool.close()
        _tape["tool"] = None
    if on:
        from mobilya.ui import workbench
        app = workbench.app()
        view = _view(app.document) if getattr(app, "document", None) else None
        if view is None:
            app._message(tr("Open a project with its 3D view first."), False)
            on = False
        else:
            tool = Tape(app, app.document, view)
            tool.listen()
            _tape["tool"] = tool
            hint = (tr("Tape measure: click the first point, then the second. Esc or a right click ends it.") + " "
                    + tr("Arrow keys, Page Up/Down or X/Y/Z lock one axis; hold Shift for the nearest axis."))
            app._message(hint, True)
            _status(hint)
    _sync(on)
    return on


def _sync(on: bool) -> None:
    try:
        import FreeCADGui
        for action in FreeCADGui.Command.get(TAPE_COMMAND).getAction():
            if action.isCheckable() and action.isChecked() != on:
                action.blockSignals(True)
                action.setChecked(on)
                action.blockSignals(False)
    except Exception:  # noqa: BLE001 - no GUI
        pass
